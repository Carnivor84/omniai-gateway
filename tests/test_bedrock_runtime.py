"""Offline AWS Bedrock Converse integration checks; no AWS account required."""
import json
import httpx
from fastapi.testclient import TestClient
import gateway
import bedrock_runtime


def test_bedrock_converse_sdk_contract(monkeypatch):
    seen = {}
    class FakeClient:
        def converse(self, **kwargs):
            seen.update(kwargs)
            return {
                "output": {"message": {"role": "assistant", "content": [{"text": "Hello back"}]}},
                "stopReason": "end_turn",
                "usage": {"inputTokens": 3, "outputTokens": 2, "totalTokens": 5},
            }
    monkeypatch.setattr(bedrock_runtime.boto3, "client", lambda *a, **kw: FakeClient())
    result = bedrock_runtime.converse("anthropic.claude-test-v1", "eu-west-1", {
        "model": "auto", "messages": [{"role": "user", "content": "Hello"}]
    })
    assert seen["modelId"] == "anthropic.claude-test-v1"
    assert seen["messages"] == [{"role": "user", "content": [{"text": "Hello"}]}]
    assert result["choices"][0]["message"]["content"] == "Hello back"
    assert result["usage"]["total_tokens"] == 5


def test_bedrock_gateway_route(monkeypatch, tmp_path):
    monkeypatch.setenv("GATEWAY_DB", str(tmp_path / "bedrock.sqlite3"))
    monkeypatch.setenv("GATEWAY_API_KEY", "test-secret")
    monkeypatch.setenv("GATEWAY_RPM", "0")
    monkeypatch.setenv("GATEWAY_DAILY_REQUESTS", "0")
    monkeypatch.setenv("GATEWAY_PROVIDERS", json.dumps([{
        "base_url": "https://bedrock-runtime.eu-west-1.amazonaws.com",
        "model": "anthropic.claude-test-v1",
        "key_env": "AWS_ACCESS_KEY_ID",
        "protocol": "bedrock",
        "aws_region": "eu-west-1",
        "allow_translation": True
    }]))
    async def fake_converse(model, region, body, timeout=60):
        assert model == "anthropic.claude-test-v1"
        assert region == "eu-west-1"
        return {"id": "bedrock", "object": "chat.completion", "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
    monkeypatch.setattr(gateway.bedrock_runtime, "aconverse", fake_converse)
    with TestClient(gateway.app) as client:
        response = client.post("/v1/chat/completions",
            headers={"Authorization": "Bearer test-secret"},
            json={"model": "auto", "messages": [{"role": "user", "content": "Hi"}]})
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "OK"
