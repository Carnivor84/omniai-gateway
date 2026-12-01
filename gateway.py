"""Minimal self-hosted gateway prototype. Non-streaming chat only."""
import os
import json
import secrets
import httpx
from fastapi import FastAPI, Request, HTTPException

app = FastAPI(title="OmniAI Gateway", version="0.1.0-dev")

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/v1/chat/completions")
async def chat(request: Request):
    key = os.environ.get("GATEWAY_API_KEY", "")
    if not key or not secrets.compare_digest(request.headers.get("authorization", ""), "Bearer " + key):
        raise HTTPException(401, "Invalid gateway credentials")
    body = await request.json()
    if not isinstance(body, dict) or body.get("stream"):
        raise HTTPException(400, "Only non-streaming chat requests are supported")
    try:
        providers = json.loads(os.environ.get("GATEWAY_PROVIDERS", "[]"))
    except ValueError:
        raise HTTPException(503, "Invalid provider configuration")
    async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
        for provider in providers:
            payload = {**body, "model": provider["model"]}
            token = os.environ.get(provider["key_env"], "")
            headers = {"Authorization": "Bearer " + token} if token else {}
            try:
                response = await client.post(provider["base_url"].rstrip("/") + "/chat/completions", json=payload, headers=headers)
                if response.status_code in (408, 429, 500, 502, 503, 504):
                    continue
                if response.is_success:
                    return response.json()
                raise HTTPException(response.status_code, "Upstream rejected request")
            except httpx.RequestError:
                continue
    raise HTTPException(503, "No configured provider available")
