import pytest
import httpx
from fastapi.testclient import TestClient
import gateway

@pytest.fixture
def client(monkeypatch,tmp_path):
    monkeypatch.setenv('GATEWAY_DB',str(tmp_path/'test.sqlite3'))
    monkeypatch.setenv('GATEWAY_RPM','0')
    monkeypatch.setenv('GATEWAY_DAILY_REQUESTS','0')
    monkeypatch.setenv("GATEWAY_API_KEY","test-secret")
    monkeypatch.setenv("GATEWAY_PROVIDERS","[]")
    return TestClient(gateway.app)

AUTH={"Authorization":"Bearer test-secret"}

def test_health(client):
    assert client.get("/health").json()=={"status":"ok"}

def test_auth(client):
    assert client.post("/v1/chat/completions",json={}).status_code==401

def test_empty_stream(client):
    assert client.post("/v1/chat/completions",headers=AUTH,json={"stream":True}).status_code==503

def test_anthropic_auth(client):
    assert client.post("/v1/messages",json={}).status_code==401

def test_models(client):
    assert client.get("/v1/models",headers=AUTH).json()["data"][0]["id"]=="auto"

def test_stats_auth(client):
    assert client.get("/admin/stats").status_code==401

def test_fallback(client,monkeypatch):
    monkeypatch.setenv("GATEWAY_PROVIDERS",'[{"base_url":"https://first.example/v1","model":"a","key_env":"A"},{"base_url":"https://second.example/v1","model":"b","key_env":"B"}]')
    original=httpx.AsyncClient
    def handler(request):
        if request.url.host=="first.example":
            return httpx.Response(429)
        return httpx.Response(200,json={"model":"b"})
    monkeypatch.setattr(gateway.httpx,"AsyncClient",lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    assert client.post("/v1/chat/completions",headers=AUTH,json={"model":"auto","messages":[]}).json()=={"model":"b"}

def test_quota(client,monkeypatch):
    monkeypatch.setenv('GATEWAY_DAILY_REQUESTS','1')
    assert client.post('/v1/chat/completions',headers=AUTH,json={}).status_code==503
    assert client.post('/v1/chat/completions',headers=AUTH,json={}).status_code==429
