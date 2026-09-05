from __future__ import annotations

from tests.conftest import make_image_bytes


def _create_claim_with_evidence(client, **image_kwargs) -> tuple[str, str]:
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-AN"}).json()["id"]
    data = make_image_bytes(**image_kwargs)
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    ).json()
    return claim_id, evidence["id"]


def test_run_analysis_returns_structured_result(client):
    claim_id, evidence_id = _create_claim_with_evidence(client, width=800, height=600, checker=True)

    resp = client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 201
    body = resp.json()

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
        assert field in body, f"missing required field: {field}"

    assert body["claim_id"] == claim_id
    assert body["evidence_id"] == evidence_id
    assert body["signal_name"] == "baseline_evidence_quality"
    assert body["signal_status"] == "BASELINE_ONLY"
    assert isinstance(body["signal_value"], float)
    assert 0.0 <= body["signal_value"] <= 1.0
    assert "baseline" in body["explanation"].lower()


def test_run_analysis_updates_claim_status(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    claim = client.get(f"/api/claims/{claim_id}").json()
    assert claim["status"] == "ANALYZED"


def test_get_analysis_before_running_returns_404(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 404


def test_get_analysis_after_running_returns_result(client):
    claim_id, evidence_id = _create_claim_with_evidence(client)
    posted = client.post(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis").json()

    resp = client.get(f"/api/claims/{claim_id}/evidence/{evidence_id}/analysis")
    assert resp.status_code == 200
    assert resp.json()["id"] == posted["id"]


def test_analysis_for_missing_evidence_returns_404(client):
    claim_id = client.post("/api/claims", json={"order_reference": "ORD-X"}).json()["id"]
    resp = client.post(f"/api/claims/{claim_id}/evidence/does-not-exist/analysis")
    assert resp.status_code == 404
