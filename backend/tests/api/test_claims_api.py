from __future__ import annotations


def test_create_claim(client):
    resp = client.post(
        "/api/claims",
        json={
            "order_reference": "ORD-1001",
            "claim_reason_category": "DAMAGED",
            "claim_reason_text": "Arrived with a cracked screen",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["order_reference"] == "ORD-1001"
    assert body["status"] == "CREATED"
    assert "id" in body


def test_create_claim_rejects_missing_order_reference(client):
    resp = client.post("/api/claims", json={"claim_reason_category": "DAMAGED"})
    assert resp.status_code == 422


def test_list_claims(client):
    client.post("/api/claims", json={"order_reference": "ORD-A"})
    client.post("/api/claims", json={"order_reference": "ORD-B"})
    resp = client.get("/api/claims")
    assert resp.status_code == 200
    refs = [c["order_reference"] for c in resp.json()]
    assert "ORD-A" in refs and "ORD-B" in refs


def test_get_claim_detail(client):
    created = client.post("/api/claims", json={"order_reference": "ORD-C"}).json()
    resp = client.get(f"/api/claims/{created['id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == created["id"]
    assert body["evidence"] == []


def test_get_claim_not_found_returns_structured_error(client):
    resp = client.get("/api/claims/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "not_found"
