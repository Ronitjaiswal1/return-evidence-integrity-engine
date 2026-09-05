from __future__ import annotations


def test_list_products_returns_demo_catalog(client):
    resp = client.get("/api/catalog/products")
    assert resp.status_code == 200
    products = resp.json()

    skus = {p["sku"] for p in products}
    assert skus == {
        "DEMO-PHONE-001",
        "DEMO-BACKPACK-001",
        "DEMO-SHOE-001",
        "DEMO-HEADPHONES-001",
        "DEMO-COFFEEMAKER-001",
    }
    for product in products:
        assert product["is_demo_catalog"] is True
        # No filesystem details leaked.
        assert "stored_path" not in product
        assert "image_path" not in product
