from __future__ import annotations

from io import BytesIO

from app.catalog.fixtures import CATALOG_FIXTURES
from tests.conftest import make_image_bytes, make_natural_photo_bytes

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}


def _catalog_image_bytes(sku: str) -> bytes:
    buf = BytesIO()
    _FIXTURES_BY_SKU[sku].image_generator().save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _create_claim(client, **overrides) -> str:
    payload = {"order_reference": "ORD-RISK"} | overrides
    return client.post("/api/claims", json=payload).json()["id"]


def _upload_and_analyze(client, claim_id: str, image_bytes: bytes) -> str:
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", image_bytes, "image/jpeg")},
    ).json()
    client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis")
    return evidence["id"]


def test_low_risk_scenario_yields_auto_approve(client):
    claim_id = _create_claim(
        client,
        claim_reason_category="DEFECTIVE",
        product_sku="DEMO-SHOE-001",
        claim_value_inr=2000,
    )
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-SHOE-001"))

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment")
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_tier"] == "LOW"
    assert body["recommended_action"] == "AUTO_APPROVE"
    assert 0 <= body["evidence_integrity_score"] <= 100
    assert body["potential_exposure_inr"] == 2000


def test_high_risk_scenario_yields_hold(client):
    claim_id = _create_claim(
        client,
        claim_reason_category="WRONG_ITEM",
        product_sku="DEMO-SHOE-001",
        claim_value_inr=2499,
    )
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-COFFEEMAKER-001"))

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment")
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_tier"] == "HIGH"
    assert body["recommended_action"] == "HOLD_REQUEST_ADDITIONAL_EVIDENCE"
    assert body["potential_exposure_inr"] == 2499
    assert len(body["key_factors"]) > 0


def test_medium_risk_reuse_scenario_yields_manual_review(client):
    data = make_natural_photo_bytes(seed=555)

    claim_a = _create_claim(client, order_reference="ORD-A")
    _upload_and_analyze(client, claim_a, data)

    claim_b = _create_claim(client, order_reference="ORD-B", claim_value_inr=1500)
    evidence_b_id = _upload_and_analyze(client, claim_b, data)

    resp = client.get(f"/api/claims/{claim_b}/evidence/{evidence_b_id}/risk-assessment")
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_tier"] in ("MEDIUM", "HIGH")
    assert body["recommended_action"] != "AUTO_APPROVE"


def test_insufficient_evidence_does_not_become_high_or_auto_approve(client):
    tiny = BytesIO()
    from PIL import Image

    Image.new("RGB", (20, 20), (100, 100, 100)).save(tiny, format="JPEG")

    claim_id = _create_claim(client, claim_reason_category="OTHER")
    evidence_id = _upload_and_analyze(client, claim_id, tiny.getvalue())

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment")
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_tier"] != "HIGH"
    assert body["recommended_action"] != "AUTO_APPROVE"
    assert body["insufficient_evidence_note"] is not None


def test_no_claim_value_yields_no_exposure_figure(client):
    claim_id = _create_claim(client, claim_reason_category="OTHER")
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment")
    body = resp.json()
    assert body["claim_value_inr"] is None
    assert body["potential_exposure_inr"] is None


def test_risk_assessment_before_analysis_returns_404(client):
    claim_id = _create_claim(client)
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_image_bytes(), "image/jpeg")},
    ).json()

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence['id']}/risk-assessment")
    assert resp.status_code == 404


def test_response_includes_all_five_normalized_signals(client):
    claim_id = _create_claim(client)
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    signal_names = {s["signal_name"] for s in body["signals"]}
    assert signal_names == {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }


def test_response_never_exposes_filesystem_paths_or_weights(client):
    claim_id = _create_claim(client)
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    serialized = str(body)
    assert "/data/evidence/" not in serialized
    assert "base_weight" not in serialized
    assert "stored_path" not in serialized


def test_response_never_states_fraud_outright(client):
    claim_id = _create_claim(client, claim_reason_category="WRONG_ITEM", product_sku="DEMO-SHOE-001")
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-COFFEEMAKER-001"))

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    lowered = body["explanation"].lower()
    for phrase in ("fraud detected", "customer is fraudulent", "confirmed fraud", "malicious customer"):
        assert phrase not in lowered


def test_client_cannot_submit_its_own_score(client):
    """The backend must calculate the score -- there is no request body /
    query param on this GET endpoint that could influence it at all."""
    claim_id = _create_claim(client)
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    resp = client.get(
        f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment"
        "?evidence_integrity_score=100&risk_tier=LOW"
    )
    body = resp.json()
    # Query params silently ignored by FastAPI (not declared on the route) --
    # the score still reflects the actual computed signals, not the query string.
    assert isinstance(body["evidence_integrity_score"], int)


# --- Merchant economics (Phase 2F) -----------------------------------------


def test_low_risk_claim_reports_economics_with_zero_review_cost(client):
    claim_id = _create_claim(
        client,
        claim_reason_category="DEFECTIVE",
        product_sku="DEMO-SHOE-001",
        claim_value_inr=2000,
    )
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-SHOE-001"))

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    assert body["risk_tier"] == "LOW"
    econ = body["economics"]
    assert econ["potential_exposure_inr"] == 2000
    assert econ["estimated_review_cost_inr"] == 0
    assert econ["estimated_false_positive_cost_inr"] == 0
    assert econ["expected_net_savings_inr"] == 0
    assert econ["roi"] == "NOT_AVAILABLE"
    assert econ["assumptions_version"] == "economics-v1"


def test_medium_risk_claim_reports_positive_review_cost(client):
    data = make_natural_photo_bytes(seed=777)

    claim_a = _create_claim(client, order_reference="ORD-ECON-A")
    _upload_and_analyze(client, claim_a, data)

    claim_b = _create_claim(client, order_reference="ORD-ECON-B", claim_value_inr=1500)
    evidence_b_id = _upload_and_analyze(client, claim_b, data)

    body = client.get(f"/api/claims/{claim_b}/evidence/{evidence_b_id}/risk-assessment").json()
    assert body["risk_tier"] in ("MEDIUM", "HIGH")
    assert body["recommended_action"] != "AUTO_APPROVE"
    econ = body["economics"]
    assert econ["estimated_review_cost_inr"] == 40
    assert econ["estimated_avoidable_loss_inr"] is not None
    assert econ["estimated_avoidable_loss_inr"] >= 0
    assert isinstance(econ["roi"], (int, float))


def test_high_risk_claim_reports_avoidable_loss_and_net_savings(client):
    claim_id = _create_claim(
        client,
        claim_reason_category="WRONG_ITEM",
        product_sku="DEMO-SHOE-001",
        claim_value_inr=5000,
    )
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-COFFEEMAKER-001"))

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    assert body["risk_tier"] == "HIGH"
    econ = body["economics"]
    assert econ["potential_exposure_inr"] == 5000
    assert econ["estimated_avoidable_loss_inr"] == 2500  # 5000 * 0.50 HIGH-tier rate
    assert econ["estimated_review_cost_inr"] == 40
    assert econ["estimated_false_positive_cost_inr"] > 0
    assert econ["expected_net_savings_inr"] == (
        econ["estimated_avoidable_loss_inr"] - econ["estimated_review_cost_inr"] - econ["estimated_false_positive_cost_inr"]
    )
    assert isinstance(econ["roi"], (int, float))


def test_missing_claim_value_yields_null_economics_fields(client):
    claim_id = _create_claim(client, claim_reason_category="OTHER")
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    econ = body["economics"]
    assert econ["claim_value_inr"] is None
    assert econ["potential_exposure_inr"] is None
    assert econ["estimated_avoidable_loss_inr"] is None
    assert econ["estimated_review_cost_inr"] is None
    assert econ["estimated_false_positive_cost_inr"] is None
    assert econ["expected_net_savings_inr"] is None
    assert econ["roi"] is None
    assert econ["assumptions_version"] == "economics-v1"


def test_client_cannot_submit_its_own_economics_values(client):
    """Same guarantee as test_client_cannot_submit_its_own_score, extended
    to the economics block: this is a GET endpoint with no accepted body,
    so a client-supplied 'expected_net_savings'/'loss_probability' query
    string has no effect on the server-computed figures."""
    claim_id = _create_claim(client, claim_reason_category="WRONG_ITEM", product_sku="DEMO-SHOE-001", claim_value_inr=999)
    evidence_id = _upload_and_analyze(client, claim_id, _catalog_image_bytes("DEMO-COFFEEMAKER-001"))

    resp = client.get(
        f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment"
        "?expected_net_savings=999999&loss_probability=0&risk_score=100"
    )
    body = resp.json()
    econ = body["economics"]
    assert econ["potential_exposure_inr"] == 999
    assert econ["expected_net_savings_inr"] != 999999
    assert "loss_probability" not in econ
    assert "risk_score" not in econ


def test_response_never_exposes_economics_config_internals(client):
    claim_id = _create_claim(client)
    evidence_id = _upload_and_analyze(client, claim_id, make_image_bytes())

    body = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/risk-assessment").json()
    serialized = str(body)
    assert "manual_review_cost_inr" not in serialized  # internal parameter name, not the computed field
    assert "avoidable_loss_rate_by_tier" not in serialized
    assert "fraud_probability" not in serialized
    assert "loss_probability" not in serialized
