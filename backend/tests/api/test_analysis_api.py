from __future__ import annotations

from io import BytesIO

from app.catalog.fixtures import CATALOG_FIXTURES
from tests.conftest import make_image_bytes, make_natural_photo_bytes, make_spliced_photo_bytes

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}


def _catalog_image_bytes(sku: str) -> bytes:
    buf = BytesIO()
    _FIXTURES_BY_SKU[sku].image_generator().save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _create_claim_with_evidence(client, **image_kwargs) -> tuple[str, str]:
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-AN"}).json()["id"]
    data = make_image_bytes(**image_kwargs)
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    ).json()
    return claim_id, evidence["id"]


def _signal(report: dict, name: str) -> dict:
    matches = [s for s in report["signals"] if s["signal_name"] == name]
    assert matches, f"signal '{name}' not present in report: {report}"
    return matches[0]


def test_run_analysis_returns_report_with_both_signals(client):
    claim_id, evidence_id = _create_claim_with_evidence(client, width=800, height=600, checker=True)

    resp = client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 201
    report = resp.json()

    assert report["claim_id"] == claim_id
    assert report["evidence_id"] == evidence_id
    signal_names = {s["signal_name"] for s in report["signals"]}
    assert signal_names == {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }

    baseline = _signal(report, "baseline_evidence_quality")
    for field in (
        "claim_id",
        "evidence_id",
        "signal_name",
        "signal_value",
        "signal_status",
        "explanation",
        "analysis_timestamp",
        "model_version",
    ):
        assert field in baseline, f"missing required field: {field}"
    assert baseline["signal_status"] == "BASELINE_ONLY"
    assert isinstance(baseline["signal_value"], float)
    assert 0.0 <= baseline["signal_value"] <= 1.0

    reuse = _signal(report, "evidence_reuse")
    assert reuse["signal_status"] == "NO_PRIOR_MATCH"
    assert reuse["signal_value"] is None  # nothing to compare against yet
    assert reuse["model_version"] == "reuse-phash-v1"
    assert "not a fraud determination" in reuse["explanation"].lower()


def test_run_analysis_updates_claim_status(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    claim = client.get(f"/api/claims/{claim_id}").json()
    assert claim["status"] == "ANALYZED"


def test_get_analysis_before_running_returns_404(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 404


def test_get_analysis_after_running_returns_report(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    posted = client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis").json()

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 200
    fetched = resp.json()
    posted_ids = {s["id"] for s in posted["signals"]}
    fetched_ids = {s["id"] for s in fetched["signals"]}
    assert posted_ids == fetched_ids


def test_analysis_for_missing_evidence_returns_404(client):
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-X"}).json()["id"]
    resp = client.post(f"/api/claims/{claim_id}/evidence/does-not-exist/analysis")
    assert resp.status_code == 404


def test_duplicate_evidence_across_claims_triggers_high_similarity_reuse(client):
    """Upload evidence A, analyze it (no prior match yet). Upload the exact
    same image bytes as evidence B on a *different* claim, analyze it, and
    confirm the reuse signal flags it -- this is the core Phase 2A scenario
    from the task brief."""
    data = make_image_bytes(width=640, height=480, checker=True)

    claim_a_id = client.post("/api/claims", json={"order_reference": "ORD-DUP-A"}).json()["id"]
    evidence_a = client.post(
        f"/api/claims/{claim_a_id}/evidence",
        files={"file": ("a.jpg", data, "image/jpeg")},
    ).json()
    client.post(f"/api/claims/{claim_a_id}/evidence/{evidence_a['id']}/analysis")

    claim_b_id = client.post("/api/claims", json={"order_reference": "ORD-DUP-B"}).json()["id"]
    evidence_b = client.post(
        f"/api/claims/{claim_b_id}/evidence",
        files={"file": ("b.jpg", data, "image/jpeg")},
    ).json()
    report_b = client.post(f"/api/claims/{claim_b_id}/evidence/{evidence_b['id']}/analysis").json()

    reuse = _signal(report_b, "evidence_reuse")
    assert reuse["signal_status"] == "HIGH_SIMILARITY_REUSE"
    assert reuse["signal_value"] == 1.0
    assert reuse["raw_signals"]["matched_evidence_id"] == evidence_a["id"]
    assert reuse["raw_signals"]["matched_claim_id"] == claim_a_id
    assert reuse["raw_signals"]["sha256_exact_match"] is True
    # No filesystem paths or unrelated PII leaked into the response.
    assert "stored_path" not in reuse["raw_signals"]
    assert "/data/evidence/" not in str(reuse["raw_signals"])


def test_unrelated_evidence_does_not_trigger_reuse(client):
    """Two genuinely different images across two claims should not match."""
    claim_a_id = client.post("/api/claims", json={"order_reference": "ORD-UNREL-A"}).json()["id"]
    data_a = make_image_bytes(width=640, height=480, color=(10, 20, 200), checker=True)
    evidence_a = client.post(
        f"/api/claims/{claim_a_id}/evidence",
        files={"file": ("a.jpg", data_a, "image/jpeg")},
    ).json()
    client.post(f"/api/claims/{claim_a_id}/evidence/{evidence_a['id']}/analysis")

    claim_b_id = client.post("/api/claims", json={"order_reference": "ORD-UNREL-B"}).json()["id"]
    data_b = make_image_bytes(width=640, height=480, color=(240, 240, 240), checker=False)
    evidence_b = client.post(
        f"/api/claims/{claim_b_id}/evidence",
        files={"file": ("b.jpg", data_b, "image/jpeg")},
    ).json()
    report_b = client.post(f"/api/claims/{claim_b_id}/evidence/{evidence_b['id']}/analysis").json()

    reuse = _signal(report_b, "evidence_reuse")
    assert reuse["signal_status"] == "NO_PRIOR_MATCH"
    assert reuse["signal_value"] is not None  # a real comparison was made


def test_sku_consistency_full_path_correct_sku_image(client):
    """create claim with SKU -> upload evidence -> analyze -> verify SKU signal."""
    claim_id = client.post(
        "/api/claims",
        json={"order_reference": "ORD-SKU-1", "product_sku": "DEMO-SHOE-001"},
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("shoe.jpg", _catalog_image_bytes("DEMO-SHOE-001"), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    sku = _signal(report, "sku_consistency")
    assert sku["signal_status"] == "SKU_MATCH"
    assert sku["raw_signals"]["claimed_sku"] == "DEMO-SHOE-001"
    assert sku["raw_signals"]["matched_sku"] == "DEMO-SHOE-001"
    assert sku["model_version"] == "sku-consistency-v1"
    assert "not independently validated as a fraud classifier" in sku["explanation"].lower()
    # No catalog filesystem paths leaked.
    assert "stored_path" not in sku["raw_signals"]
    assert "/data/catalog" not in str(sku["raw_signals"])


def test_sku_consistency_full_path_different_sku_image(client):
    claim_id = client.post(
        "/api/claims",
        json={"order_reference": "ORD-SKU-2", "product_sku": "DEMO-SHOE-001"},
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("wrong.jpg", _catalog_image_bytes("DEMO-COFFEEMAKER-001"), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    sku = _signal(report, "sku_consistency")
    assert sku["signal_status"] == "SKU_MISMATCH"
    assert "manual verification is recommended" in sku["explanation"].lower()


def test_sku_consistency_full_path_missing_sku(client):
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-SKU-3"}).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("shoe.jpg", _catalog_image_bytes("DEMO-SHOE-001"), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    sku = _signal(report, "sku_consistency")
    assert sku["signal_status"] == "INSUFFICIENT_EVIDENCE"
    assert sku["signal_value"] is None


def test_claim_create_and_read_round_trips_product_sku(client):
    created = client.post(
        "/api/claims",
        json={"order_reference": "ORD-SKU-4", "product_sku": "DEMO-PHONE-001"},
    ).json()
    assert created["product_sku"] == "DEMO-PHONE-001"

    fetched = client.get(f"/api/claims/{created['id']}").json()
    assert fetched["product_sku"] == "DEMO-PHONE-001"


def test_claim_evidence_consistency_full_path_wrong_product_match(client):
    """create claim with claim type -> upload evidence -> analyze -> verify
    claim/evidence signal (Phase 2C's core scenario)."""
    claim_id = client.post(
        "/api/claims",
        json={
            "order_reference": "ORD-CEC-1",
            "claim_reason_category": "WRONG_ITEM",
            "product_sku": "DEMO-SHOE-001",
        },
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("shoe.jpg", _catalog_image_bytes("DEMO-SHOE-001"), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    claim_evidence = _signal(report, "claim_evidence_consistency")
    assert claim_evidence["signal_status"] == "CLAIM_CONSISTENT"
    assert claim_evidence["raw_signals"]["claim_category"] == "WRONG_PRODUCT"
    assert claim_evidence["model_version"] == "claim-evidence-consistency-v1"
    assert "fraud" not in claim_evidence["explanation"].lower() or "not a fraud" in claim_evidence["explanation"].lower()


def test_claim_evidence_consistency_full_path_wrong_product_mismatch(client):
    claim_id = client.post(
        "/api/claims",
        json={
            "order_reference": "ORD-CEC-2",
            "claim_reason_category": "WRONG_ITEM",
            "product_sku": "DEMO-SHOE-001",
        },
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("wrong.jpg", _catalog_image_bytes("DEMO-COFFEEMAKER-001"), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    claim_evidence = _signal(report, "claim_evidence_consistency")
    assert claim_evidence["signal_status"] == "CLAIM_EVIDENCE_MISMATCH"


def test_claim_evidence_consistency_full_path_damaged_claim(client):
    claim_id = client.post(
        "/api/claims",
        json={"order_reference": "ORD-CEC-3", "claim_reason_category": "DAMAGED"},
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_image_bytes(width=800, height=600, checker=True), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    claim_evidence = _signal(report, "claim_evidence_consistency")
    assert claim_evidence["signal_status"] in ("CLAIM_REVIEW", "CLAIM_CONSISTENT")
    assert claim_evidence["raw_signals"]["claim_category"] == "DAMAGED_PRODUCT"


def test_claim_evidence_consistency_full_path_unknown_category(client):
    claim_id = client.post(
        "/api/claims",
        json={"order_reference": "ORD-CEC-4", "claim_reason_category": "OTHER"},
    ).json()["id"]

    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_image_bytes(), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    claim_evidence = _signal(report, "claim_evidence_consistency")
    assert claim_evidence["signal_status"] == "INSUFFICIENT_EVIDENCE"
    assert claim_evidence["signal_value"] is None


def test_all_four_signals_present_in_report(client):
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-CEC-5"}).json()["id"]
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_image_bytes(), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    signal_names = {s["signal_name"] for s in report["signals"]}
    assert signal_names == {
        "baseline_evidence_quality",
        "evidence_reuse",
        "sku_consistency",
        "claim_evidence_consistency",
        "digital_evidence_integrity",
    }


# --- Digital evidence integrity, full API path (Phase 2D) -------------------


def test_digital_evidence_integrity_full_path_normal_photo(client):
    """create claim -> upload evidence -> analyze -> retrieve digital
    integrity signal (Phase 2D's core scenario)."""
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-DEI-1"}).json()["id"]
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_natural_photo_bytes(), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    digital_integrity = _signal(report, "digital_evidence_integrity")
    assert digital_integrity["signal_status"] == "NO_INTEGRITY_CONCERN"
    assert digital_integrity["model_version"] == "digital-integrity-v1"
    assert "does not establish that the customer" in digital_integrity["explanation"].lower()
    for field in ("forensic_indicators", "compression_indicators", "metadata_indicators", "model_indicators"):
        assert field in digital_integrity["raw_signals"]

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis")
    assert resp.status_code == 200
    fetched_digital_integrity = _signal(resp.json(), "digital_evidence_integrity")
    assert fetched_digital_integrity["signal_status"] == "NO_INTEGRITY_CONCERN"


def test_digital_evidence_integrity_full_path_spliced_photo(client):
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-DEI-2"}).json()["id"]
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", make_spliced_photo_bytes(), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    digital_integrity = _signal(report, "digital_evidence_integrity")
    assert digital_integrity["signal_status"] == "MANIPULATION_INDICATORS"
    lowered = digital_integrity["explanation"].lower()
    for phrase in ("fraud detected", "customer is fraudulent", "malicious customer", "customer fabricated"):
        assert phrase not in lowered


def test_digital_evidence_integrity_full_path_insufficient_evidence(client):
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (20, 20), (100, 100, 100)).save(buf, format="JPEG")

    claim_id = client.post("/api/claims", json={"order_reference": "ORD-DEI-3"}).json()["id"]
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("tiny.jpg", buf.getvalue(), "image/jpeg")},
    ).json()

    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()

    digital_integrity = _signal(report, "digital_evidence_integrity")
    assert digital_integrity["signal_status"] == "INSUFFICIENT_EVIDENCE"
    assert digital_integrity["signal_value"] is None
