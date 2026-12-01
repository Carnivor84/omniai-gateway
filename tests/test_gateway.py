import pytest
from fastapi.testclient import TestClient
import gateway

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("GATEWAY_API_KEY", "test-secret")
    monkeypatch.setenv("GATEWAY_PROVIDERS", "[]")
    return TestClient(gateway.app)

def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}

def test_requires_auth(client):
    assert client.post("/v1/chat/completions", json={}).status_code == 401

def test_streaming_rejected(client):
    assert client.post("/v1/chat/completions", headers={"Authorization":"Bearer test-secret"}, json={"stream":True}).status_code == 400

def test_no_providers(client):
    assert client.post("/v1/chat/completions", headers={"Authorization":"Bearer test-secret"}, json={"messages":[]}).status_code == 503
