"""Workspace isolation (X-Workspace-Id) and the one-click demo scenarios.

The hosted demo serves many visitors from one database, so each browser
sends its own workspace id: claims are listed, and compared for evidence
reuse, only within that workspace. Requests without the header use the
default shared workspace, which is the pre-workspace behaviour.
"""
from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image

WS_A = {"X-Workspace-Id": "workspace-aaaa"}
WS_B = {"X-Workspace-Id": "workspace-bbbb"}


def _create_claim(client, headers=None, **overrides) -> str:
    payload = {"order_reference": "ORD-WS"} | overrides
    resp = client.post("/api/claims", json=payload, headers=headers or {})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _reference_png(client, sku: str, max_dimension: int | None = None) -> bytes:
    params = {"max_dimension": max_dimension} if max_dimension else None
    resp = client.get(f"/api/catalog/products/{sku}/reference-image", params=params)
    assert resp.status_code == 200, resp.text
    return resp.content


def _upload_and_analyze(client, claim_id: str, image_bytes: bytes) -> dict:
    evidence = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.png", image_bytes, "image/png")},
    ).json()
    report = client.post(f"/api/claims/{claim_id}/evidence/{evidence['id']}/analysis").json()
    risk = client.get(f"/api/claims/{claim_id}/evidence/{evidence['id']}/risk-assessment").json()
    return {"report": report, "risk": risk}


def _signal(report: dict, name: str) -> dict:
    return next(s for s in report["signals"] if s["signal_name"] == name)


# --- workspace isolation -------------------------------------------------


def test_claim_lists_are_isolated_per_workspace(client):
    a = _create_claim(client, WS_A)
    b = _create_claim(client, WS_B)
    shared = _create_claim(client)

    def ids(headers=None):
        return {c["id"] for c in client.get("/api/claims", headers=headers or {}).json()}

    assert ids(WS_A) == {a}
    assert ids(WS_B) == {b}
    assert ids() == {shared}


@pytest.mark.parametrize("bad", ["short", "has spaces in it", "x" * 65, "semi;colon-1234"])
def test_malformed_workspace_id_is_rejected(client, bad):
    resp = client.get("/api/claims", headers={"X-Workspace-Id": bad})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_blank_workspace_header_means_shared_workspace(client):
    shared = _create_claim(client)
    resp = client.get("/api/claims", headers={"X-Workspace-Id": "  "})
    assert {c["id"] for c in resp.json()} == {shared}


def test_evidence_reuse_is_only_detected_within_the_same_workspace(client):
    photo = _reference_png(client, "DEMO-SHOE-001")

    first = _upload_and_analyze(client, _create_claim(client, WS_A), photo)
    assert _signal(first["report"], "evidence_reuse")["signal_status"] == "NO_PRIOR_MATCH"

    other_workspace = _upload_and_analyze(client, _create_claim(client, WS_B), photo)
    assert _signal(other_workspace["report"], "evidence_reuse")["signal_status"] == "NO_PRIOR_MATCH"

    same_workspace = _upload_and_analyze(client, _create_claim(client, WS_A), photo)
    assert (
        _signal(same_workspace["report"], "evidence_reuse")["signal_status"]
        == "HIGH_SIMILARITY_REUSE"
    )


# --- catalog reference images ----------------------------------------------


def test_reference_image_is_served_as_png(client):
    image = Image.open(BytesIO(_reference_png(client, "DEMO-SHOE-001")))
    assert image.format == "PNG"
    assert image.size == (640, 480)


def test_reference_image_can_be_downscaled_keeping_aspect_ratio(client):
    image = Image.open(BytesIO(_reference_png(client, "DEMO-HEADPHONES-001", max_dimension=280)))
    assert image.size == (280, 210)


def test_reference_image_for_unknown_sku_is_404(client):
    resp = client.get("/api/catalog/products/NOPE-001/reference-image")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("bad", [0, 31, 2049])
def test_reference_image_rejects_out_of_range_dimension(client, bad):
    resp = client.get(
        "/api/catalog/products/DEMO-SHOE-001/reference-image", params={"max_dimension": bad}
    )
    assert resp.status_code == 422


# --- the three one-click demo scenarios (frontend/src/demoScenarios.ts) -----

DEMO_SCENARIOS = [
    # (reason, claimed SKU, value, evidence SKU, max_dimension, tier, action)
    ("DEFECTIVE", "DEMO-SHOE-001", 2000, "DEMO-SHOE-001", None, "LOW", "AUTO_APPROVE"),
    ("DEFECTIVE", "DEMO-BACKPACK-001", 1800, "DEMO-HEADPHONES-001", 280, "MEDIUM", "MANUAL_REVIEW"),
    ("WRONG_ITEM", "DEMO-SHOE-001", 5000, "DEMO-COFFEEMAKER-001", None, "HIGH", None),
]


@pytest.mark.parametrize(
    "reason,claimed_sku,value,evidence_sku,max_dimension,tier,action", DEMO_SCENARIOS
)
def test_demo_scenarios_produce_their_documented_tier(
    client, reason, claimed_sku, value, evidence_sku, max_dimension, tier, action
):
    claim_id = _create_claim(
        client,
        WS_A,
        claim_reason_category=reason,
        product_sku=claimed_sku,
        claim_value_inr=value,
    )
    result = _upload_and_analyze(client, claim_id, _reference_png(client, evidence_sku, max_dimension))
    assert result["risk"]["risk_tier"] == tier
    if action:
        assert result["risk"]["recommended_action"] == action


def test_demo_scenarios_are_repeatable_across_visitors(client):
    """A second visitor (new workspace) running the LOW scenario still gets LOW,
    even though the same photo was already uploaded in someone else's workspace."""
    photo = _reference_png(client, "DEMO-SHOE-001")
    for headers in (WS_A, WS_B):
        claim_id = _create_claim(
            client,
            headers,
            claim_reason_category="DEFECTIVE",
            product_sku="DEMO-SHOE-001",
            claim_value_inr=2000,
        )
        assert _upload_and_analyze(client, claim_id, photo)["risk"]["risk_tier"] == "LOW"
