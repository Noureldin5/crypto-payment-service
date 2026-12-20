"""End-to-end HTTP tests with the real FastAPI app and fake wallet/ABC."""
import pytest
from fastapi.testclient import TestClient

from app.container import get_client_service, get_payment_service, get_settings
from app.main import app

H = {"X-API-Key": "shop-secret"}


@pytest.fixture
def client(service, client_service):
    get_settings.cache_clear()
    app.dependency_overrides[get_payment_service] = lambda: service
    app.dependency_overrides[get_client_service] = lambda: client_service
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_requires_api_key(client):
    r = client.post("/payments", json={"client_id": "1", "amount": "0.1"}, headers={"X-API-Key": "bad"})
    assert r.status_code == 401


def test_create_and_get_payment(client):
    r = client.post("/payments", json={"client_id": "1", "amount": "0.5", "description": "Order 1"}, headers=H)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "SUCCESS"
    assert body["caller_service"] == "shop-service"

    r2 = client.get(f"/payments/{body['id']}", headers=H)
    assert r2.status_code == 200 and r2.json()["id"] == body["id"]


def test_declined_payment_returns_402(client):
    r = client.post("/payments", json={"client_id": "2", "amount": "1"}, headers=H)
    assert r.status_code == 402
    assert r.json()["failure_reason"] == "INSUFFICIENT_FUNDS"


def test_validation(client):
    r = client.post("/payments", json={"client_id": "1", "amount": "-1"}, headers=H)
    assert r.status_code == 422


def test_unknown_payment(client):
    assert client.get("/payments/nope", headers=H).status_code == 404


def test_list(client):
    client.post("/payments", json={"client_id": "1", "amount": "0.1"}, headers=H)
    assert len(client.get("/payments", headers=H).json()) == 1


def test_list_filters(client):
    for c, amt in [("1", "0.5"), ("1", "0.2"), ("2", "1"), ("4", "0.1")]:
        client.post("/payments", json={"client_id": c, "amount": amt}, headers=H)
    failed = client.get("/payments?status=FAILED", headers=H).json()
    assert {p["client_id"] for p in failed} == {"2", "4"}
    assert len(client.get("/payments?client_id=1", headers=H).json()) == 2
    assert client.get("/payments?client_id=1&status=FAILED", headers=H).json() == []
    assert client.get("/payments?status=BOGUS", headers=H).status_code == 422


def test_dashboard(client):
    r = client.get("/")
    assert r.status_code == 200 and "CryptoPay" in r.text


def test_summary_counts_all_payments(client):
    for c, amt in [("1", "0.5"), ("2", "1"), ("4", "0.1")]:
        client.post("/payments", json={"client_id": c, "amount": amt}, headers=H)
    s = client.get("/payments/summary", headers=H).json()
    assert s["total"] == 3 and s["success"] == 1 and s["failed"] == 2
    assert float(s["collected"]) == 0.5


def test_list_clients(client):
    r = client.get("/clients", headers=H)
    assert r.status_code == 200 and r.json()["faucet_enabled"] is True
    by_id = {c["client_id"]: c for c in r.json()["clients"]}
    assert float(by_id["1"]["balance"]) == 5 and by_id["1"]["has_wallet"] is True
    assert by_id["3"]["status"] == "BLOCKED"
    assert client.get("/clients").status_code == 422  # API key header is required


def test_top_up_then_pay(client):
    # client 2 has 0.1 BTC, so a 1 BTC payment fails until the wallet is topped up
    r = client.post("/clients/2/top-up", json={"amount": "2"}, headers=H)
    assert r.status_code == 200 and float(r.json()["balance"]) == 2.1
    pay = client.post("/payments", json={"client_id": "2", "amount": "1"}, headers=H)
    assert pay.status_code == 201


def test_top_up_errors(client, client_service):
    assert client.post("/clients/9/top-up", json={"amount": "1"}, headers=H).status_code == 404
    assert client.post("/clients/1/top-up", json={"amount": "11"}, headers=H).status_code == 422
    client_service.faucet = None
    assert client.post("/clients/1/top-up", json={"amount": "1"}, headers=H).status_code == 403
