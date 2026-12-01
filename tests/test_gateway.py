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

def test_client_key_lifecycle(client):
    issued=client.post("/admin/keys",headers=AUTH).json()
    headers={"Authorization":"Bearer "+issued["key"]}
    assert client.get("/v1/models",headers=headers).status_code==200
    assert client.get("/admin/keys",headers=headers).status_code==401
    assert client.delete("/admin/keys/"+issued["id"],headers=AUTH).status_code==200
    assert client.get("/v1/models",headers=headers).status_code==401

def test_client_rate_limit(client,monkeypatch):
    monkeypatch.setenv("GATEWAY_USER_RPM","1")
    a=client.post("/admin/keys",headers=AUTH).json()["key"]
    b=client.post("/admin/keys",headers=AUTH).json()["key"]
    for key in (a,b):
        assert client.post("/v1/chat/completions",headers={"x-api-key":key},json={}).status_code==503
    assert client.post("/v1/chat/completions",headers={"x-api-key":a},json={}).status_code==429

def test_provider_toggle(client,monkeypatch):
    monkeypatch.setenv("GATEWAY_PROVIDERS",'[{"base_url":"https://example.test/v1","model":"test-model","key_env":"TEST"}]')
    p=client.get("/admin/providers",headers=AUTH).json()[0]
    assert p["enabled"]
    assert client.put("/admin/providers/"+p["id"]+"/enabled",headers=AUTH,json={"enabled":False}).status_code==200
    assert [m["id"] for m in client.get("/v1/models",headers=AUTH).json()["data"]]==["auto"]
    assert client.put("/admin/providers/"+p["id"]+"/enabled",headers=AUTH,json={"enabled":True}).status_code==200
    assert "test-model" in [m["id"] for m in client.get("/v1/models",headers=AUTH).json()["data"]]

def test_invalid_provider_protocol(client,monkeypatch):
    monkeypatch.setenv("GATEWAY_PROVIDERS",'[{"base_url":"https://example.test/v1","model":"a","key_env":"A","protocol":"invalid"}]')
    assert client.get("/v1/models",headers=AUTH).status_code==503

def test_invalid_stream_type(client):
    assert client.post("/v1/chat/completions",headers=AUTH,json={"stream":1}).status_code==400

def test_invalid_model(client):
    assert client.post("/v1/chat/completions",headers=AUTH,json={"model":[]}).status_code==400

def test_provider_config_persistence(client):
    p=[{"base_url":"https://example.test/v1","model":"new","key_env":"TEST"}]
    assert client.put("/admin/config/providers",headers=AUTH,json=p).status_code==200
    assert client.get("/admin/config/providers",headers=AUTH).json()==p
    assert client.put("/admin/config/providers",headers=AUTH,json=[{"secret":"bad"}]).status_code==400
    assert client.get("/admin/config/providers",headers=AUTH).json()==p
    assert client.get("/admin/config/providers").status_code==401
    assert client.delete("/admin/config/providers",headers=AUTH).status_code==200
    assert client.get("/admin/config/providers",headers=AUTH).json()==[]
