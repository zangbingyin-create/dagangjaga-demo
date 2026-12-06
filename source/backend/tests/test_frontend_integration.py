from fastapi.testclient import TestClient

from app.main import app


def test_frontend_is_served_by_backend_same_origin():
    with TestClient(app) as client:
        home = client.get("/")
        script = client.get("/assets/app.js")
        samples = client.get("/data/samples.js")
    assert home.status_code == 200
    assert "DagangJaga" in home.text
    assert script.status_code == 200
    assert "Integrated bundle" in script.text
    assert samples.status_code == 200


def test_integrated_health_api_and_frontend_share_one_origin():
    with TestClient(app) as client:
        health = client.get("/health")
        orders = client.get("/api/orders")
        inventory = client.get("/api/inventory")
    assert health.status_code == 200
    assert health.json()["service"] == "DagangJaga API"
    assert orders.status_code == 200
    assert orders.json()["contract_version"] == "1.1"
    assert inventory.status_code == 200
    assert len(inventory.json()["items"]) == 6
