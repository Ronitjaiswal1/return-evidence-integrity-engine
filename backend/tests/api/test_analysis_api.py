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
    assert signal_names == {"baseline_evidence_quality", "evidence_reuse"}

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
