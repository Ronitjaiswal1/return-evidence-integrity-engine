"""The Pyodide live demo must score exactly like the server.

`app.browser_runtime.handle()` drives the same FastAPI app in-process with
threads replaced by inline calls (as in the browser). Each demo scenario is
run once through the normal HTTP test client and once through the browser
runtime, in separate workspaces so evidence-reuse history can't leak between
the two runs; score, tier and action must match exactly.
"""
from __future__ import annotations

import asyncio
import json
import uuid

import anyio.to_thread
import pytest

from app import browser_runtime

# Mirrors frontend/src/demoScenarios.ts.
SCENARIOS = [
    ("DEFECTIVE", "DEMO-SHOE-001", 2000, "DEMO-SHOE-001", None, "LOW"),
    ("DEFECTIVE", "DEMO-BACKPACK-001", 1800, "DEMO-HEADPHONES-001", 280, "MEDIUM"),
    ("WRONG_ITEM", "DEMO-SHOE-001", 5000, "DEMO-COFFEEMAKER-001", None, "HIGH"),
]


def _multipart(filename: str, content: bytes, mime: str) -> tuple[str, bytes]:
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return f"multipart/form-data; boundary={boundary}", body


def _via_browser_runtime(app, workspace: str, claim: dict, image: bytes) -> dict:
    async def call(method, path, body=b"", content_type=None):
        headers = [("X-Workspace-Id", workspace)]
        if content_type:
            headers.append(("Content-Type", content_type))
        status, _, raw = await browser_runtime.handle(method, path, headers, body, app=app)
        assert status < 300, (status, raw[:300])
        return json.loads(raw)

    async def run():
        created = await call("POST", "/api/claims", json.dumps(claim).encode(), "application/json")
        ctype, body = _multipart("photo.png", image, "image/png")
        evidence = await call("POST", f"/api/claims/{created['id']}/evidence", body, ctype)
        base = f"/api/claims/{created['id']}/evidence/{evidence['id']}"
        await call("POST", f"{base}/analysis")
        return await call("GET", f"{base}/risk-assessment")

    return asyncio.run(run())


def _via_http(client, workspace: str, claim: dict, image: bytes) -> dict:
    headers = {"X-Workspace-Id": workspace}
    created = client.post("/api/claims", json=claim, headers=headers).json()
    evidence = client.post(
        f"/api/claims/{created['id']}/evidence",
        files={"file": ("photo.png", image, "image/png")},
        headers=headers,
    ).json()
    base = f"/api/claims/{created['id']}/evidence/{evidence['id']}"
    assert client.post(f"{base}/analysis", headers=headers).status_code == 201
    return client.get(f"{base}/risk-assessment", headers=headers).json()


@pytest.mark.parametrize("reason,claimed_sku,value,evidence_sku,max_dim,expected_tier", SCENARIOS)
def test_browser_runtime_scores_match_http_api(
    client, monkeypatch, reason, claimed_sku, value, evidence_sku, max_dim, expected_tier
):
    from app.main import app

    params = {"max_dimension": max_dim} if max_dim else None
    image = client.get(f"/api/catalog/products/{evidence_sku}/reference-image", params=params).content
    claim = {
        "order_reference": "ORD-PARITY",
        "claim_reason_category": reason,
        "product_sku": claimed_sku,
        "claim_value_inr": value,
    }

    over_http = _via_http(client, "parity-http-ws", claim, image)

    # Same patch the browser applies; monkeypatch restores real threads afterwards.
    monkeypatch.setattr(anyio.to_thread, "run_sync", anyio.to_thread.run_sync)
    browser_runtime.install_inline_threadpool()
    in_browser = _via_browser_runtime(app, "parity-browser-ws", claim, image)

    assert over_http["risk_tier"] == expected_tier
    for key in ("evidence_integrity_score", "risk_tier", "recommended_action", "coverage"):
        assert in_browser[key] == over_http[key], key
    assert in_browser["economics"] == over_http["economics"]


def test_handle_requires_boot():
    with pytest.raises(RuntimeError):
        asyncio.run(browser_runtime.handle("GET", "/api/health", []))
