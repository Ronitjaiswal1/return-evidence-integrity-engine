from __future__ import annotations

from tests.conftest import make_image_bytes


def _create_claim(client) -> str:
    return client.post("/api/claims", json={"order_reference": "ORD-EV"}).json()["id"]


def test_upload_evidence_success(client):
    claim_id = _create_claim(client)
    data = make_image_bytes(width=400, height=300, fmt="JPEG")

    resp = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["claim_id"] == claim_id
    assert body["width"] == 400
    assert body["height"] == 300
    assert len(body["sha256_hash"]) == 64

    # Claim status should now reflect the upload.
    claim = client.get(f"/api/claims/{claim_id}").json()
    assert claim["status"] == "EVIDENCE_UPLOADED"
    assert len(claim["evidence"]) == 1


def test_upload_evidence_rejects_non_image(client):
    claim_id = _create_claim(client)
    resp = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("not-a-photo.txt", b"hello world" * 20, "text/plain")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_upload_evidence_for_missing_claim_returns_404(client):
    data = make_image_bytes()
    resp = client.post(
        "/api/claims/does-not-exist/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    )
    assert resp.status_code == 404


def test_retrieve_evidence(client):
    claim_id = _create_claim(client)
    data = make_image_bytes()
    uploaded = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    ).json()

    resp = client.get(f"/api/claims/{claim_id}/evidence/{uploaded['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == uploaded["id"]


def test_retrieve_evidence_file_bytes(client):
    claim_id = _create_claim(client)
    data = make_image_bytes()
    uploaded = client.post(
        f"/api/claims/{claim_id}/evidence",
        files={"file": ("photo.jpg", data, "image/jpeg")},
    ).json()

    resp = client.get(f"/api/claims/{claim_id}/evidence/{uploaded['id']}/file")
    assert resp.status_code == 200
    assert resp.content == data
