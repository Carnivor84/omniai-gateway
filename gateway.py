"""Self-hosted protocol-preserving AI gateway."""
import os
import csv
import io
import logging
import asyncio
from collections import OrderedDict

response_cache=OrderedDict()
from contextlib import asynccontextmanager
from pathlib import Path
import json
import secrets
import hashlib
import math
from urllib.parse import urlsplit
import storage
import routing
import capabilities
import distributed
import accounting
import budget
import provider_adapters
import bedrock_runtime
from urllib.parse import quote
import translation
import stream_translation
import time
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, HTMLResponse, Response

async def maintenance():
    while True:
        try:
            days=int(os.getenv("GATEWAY_USAGE_RETENTION_DAYS","0"))
            if days>0:
                await asyncio.to_thread(storage.purge_usage,days)
            if os.getenv("GATEWAY_HEALTH_CHECK","0")=="1":
                async with httpx.AsyncClient(timeout=10,follow_redirects=False) as client:
                    for p in configured():
                        token=os.getenv(p["key_env"],"")
                        headers=({"x-api-key":token,"anthropic-version":"2023-06-01"} if p.get("protocol")=="anthropic" else {"Authorization":"Bearer "+token}) if token else {}
                        try:
                            r=await client.get(p["base_url"].rstrip("/")+"/models",headers=headers)
                            routing.state(p).probe_status=r.status_code
                        except httpx.RequestError:
                            routing.state(p).probe_status=0
        except Exception:
            logging.getLogger("omniai").warning("maintenance_failed")
        await asyncio.sleep(60)

@asynccontextmanager
async def lifespan(app):
    task=asyncio.create_task(maintenance())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

app = FastAPI(title="OmniAI Gateway", version="1.0.0-rc.12",lifespan=lifespan)
ui_dir = Path(__file__).with_name("frontend") / "dist"
if ui_dir.is_dir():
    app.mount("/ui", StaticFiles(directory=ui_dir, html=True), name="ui")


def authorize(request, admin=True, scope=None):
    key = os.environ.get("GATEWAY_API_KEY", "")
    auth = request.headers.get("authorization", "")
    supplied = request.headers.get("x-api-key") or (auth[7:] if auth.startswith("Bearer ") else "")
    if key and secrets.compare_digest(supplied.encode(), key.encode()):
        return "admin"
    if supplied:
        digest = hashlib.sha256(supplied.encode()).hexdigest()
        if storage.valid_key(digest):
            role=storage.get_setting("role:"+digest) or "client"
            if (not admin and role=="client") or (role=="observer" and scope=="read") or (role=="metrics" and scope=="metrics"):
                return digest
    raise HTTPException(401, "Invalid gateway credentials")

def configured(include_disabled=False, override=None):
    try:
        providers = json.loads(override if override is not None else (storage.get_setting("providers") or os.environ.get("GATEWAY_PROVIDERS", "[]")))
        if not isinstance(providers, list):
            raise ValueError()
        for p in providers:
            if not isinstance(p, dict) or not all(isinstance(p.get(k), str) and p[k] for k in ("base_url", "model", "key_env")):
                raise ValueError()
            if set(p)-{"base_url","model","key_env","alias","protocol","allow_translation","cost_rank","input_usd_per_million","output_usd_per_million","private","responses","timeout_seconds","retries","cache_ttl_seconds","capabilities","context_window","image_usd_per_unit","speech_usd_per_character","transcription_usd_per_request","rerank_usd_per_request","tokenizer","azure_api_version","aws_region"}:
                raise ValueError()
            if any(k in p and type(p[k]) is not bool for k in ("allow_translation","private","responses")):
                raise ValueError()
            if "capabilities" in p and (not isinstance(p["capabilities"],list) or any(x not in ("chat","embeddings","images","rerank","audio_transcription","audio_speech","vision","reasoning","structured_output","pdf","audio_input","video_input") for x in p["capabilities"])):
                raise ValueError()
            if "context_window" in p and (type(p["context_window"]) is not int or p["context_window"]<=0):
                raise ValueError()
            if "tokenizer" in p and p["tokenizer"] not in ("cl100k_base","o200k_base","p50k_base","r50k_base"):
                raise ValueError()
            url = urlsplit(p["base_url"])
            if url.scheme not in ("http","https") or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError()
            if p.get("protocol","openai") not in ("openai","anthropic","gemini","vertex","bedrock"):
                raise ValueError()
            if p.get("protocol") in ("gemini","vertex") and (url.scheme!="https" or not p.get("allow_translation")):
                raise ValueError()
            if "aws_region" in p and (p.get("protocol")!="bedrock" or not isinstance(p["aws_region"],str) or not __import__("re").fullmatch(r"[a-z]{2}-[a-z]+-[0-9]",p["aws_region"])):
                raise ValueError()
            if p.get("protocol")=="bedrock" and ("aws_region" not in p or url.scheme!="https" or not p.get("allow_translation")):
                raise ValueError()
            if "azure_api_version" in p and (p.get("protocol","openai")!="openai" or url.scheme!="https" or not isinstance(p["azure_api_version"],str) or not __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}(?:-preview)?",p["azure_api_version"])):
                raise ValueError()
            if "alias" in p and (not isinstance(p["alias"],str) or not p["alias"]):
                raise ValueError()
            for field,maximum in (("retries",3),("cache_ttl_seconds",3600)):
                if field in p and (type(p[field]) is not int or not 0<=p[field]<=maximum):
                    raise ValueError()
            if "timeout_seconds" in p and (type(p["timeout_seconds"]) not in (int,float) or not 1<=p["timeout_seconds"]<=600):
                raise ValueError()
            for field in ("cost_rank","input_usd_per_million","output_usd_per_million","image_usd_per_unit","speech_usd_per_character","transcription_usd_per_request","rerank_usd_per_request"):
                if field in p and (type(p[field]) not in (int,float) or not math.isfinite(p[field]) or p[field]<0):
                    raise ValueError()
        disabled = storage.disabled_providers()
        return [p for p in providers if include_disabled or provider_id(p) not in disabled]
    except (ValueError, TypeError):
        raise HTTPException(503, "Invalid provider configuration")

def provider_id(p):
    return hashlib.sha256(json.dumps(routing.identity(p)).encode()).hexdigest()

@app.get("/admin/config/providers")
async def read_provider_config(request: Request):
    authorize(request)
    return configured(True)

@app.put("/admin/config/providers")
async def write_provider_config(request: Request):
    authorize(request)
    try:
        body=await request.json()
        raw=json.dumps(body,allow_nan=False)
        configured(True,override=raw)
    except (ValueError,TypeError,HTTPException):
        raise HTTPException(400,"Invalid provider configuration")
    response_cache.clear()
    await asyncio.to_thread(distributed.invalidate)
    storage.set_setting("providers",raw)
    storage.audit("admin","config_update")
    return {"saved":True}

@app.delete("/admin/config/providers")
async def reset_provider_config(request: Request):
    authorize(request)
    response_cache.clear()
    await asyncio.to_thread(distributed.invalidate)
    storage.set_setting("providers",None)
    storage.audit("admin","config_reset")
    return {"reset":True}

@app.put("/admin/providers/{pid}/enabled")
async def enable_provider(pid: str, request: Request):
    authorize(request)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400,"Invalid JSON")
    if not isinstance(body, dict) or type(body.get("enabled")) is not bool:
        raise HTTPException(400, "Expected boolean enabled")
    if pid not in {provider_id(p) for p in configured(True)}:
        raise HTTPException(404, "Unknown provider")
    storage.set_provider_enabled(pid, body["enabled"])
    storage.audit("admin","provider_toggle",pid)
    return {"enabled":body["enabled"]}

@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/v1/models")
async def models(request: Request):
    authorize(request, admin=False)
    names = sorted({p.get("alias", p["model"]) for p in configured()} | {"auto"})
    return {"object":"list","data":[{"id":n,"object":"model","owned_by":"gateway"} for n in names]}

@app.post("/admin/keys")
async def create_key(request: Request):
    authorize(request)
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    storage.add_key(digest)
    storage.audit("admin","key_create",digest)
    return {"id":digest,"key":token}

@app.get("/admin/keys")
async def list_keys(request: Request):
    authorize(request)
    return storage.list_keys()

@app.delete("/admin/keys/{key_id}")
async def revoke_key(key_id: str, request: Request):
    authorize(request)
    storage.revoke_key(key_id)
    storage.audit("admin","key_revoke",key_id)
    return {"revoked":True}

@app.get("/admin/usage")
async def all_usage(request: Request):
    authorize(request)
    return storage.user_usage()

@app.get("/v1/usage")
async def own_usage(request: Request):
    return storage.user_usage(authorize(request,admin=False))

@app.put("/admin/keys/{key_id}/policy")
async def key_policy(key_id:str,request:Request):
    authorize(request)
    if not storage.valid_key(key_id):
        raise HTTPException(404,"Unknown key")
    try:
        p=await request.json()
        if not isinstance(p,dict) or set(p)-{"models","daily_budget_usd"}:
            raise ValueError()
        if "models" in p and (not isinstance(p["models"],list) or not all(isinstance(m,str) for m in p["models"])):
            raise ValueError()
        if "daily_budget_usd" in p and (type(p["daily_budget_usd"]) not in (int,float) or not math.isfinite(p["daily_budget_usd"]) or p["daily_budget_usd"]<0):
            raise ValueError()
    except (ValueError,TypeError):
        raise HTTPException(400,"Invalid policy")
    storage.set_setting("policy:"+key_id,json.dumps(p))
    storage.audit("admin","policy_update",key_id)
    return p

@app.get("/admin/usage/page")
async def usage_page(request:Request,limit:int=100,offset:int=0):
    authorize(request)
    return storage.usage_page(limit=max(1,min(limit,1000)),offset=max(0,offset))

@app.get("/admin/usage.csv")
async def usage_csv(request:Request):
    authorize(request)
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=["principal","day","model","metric","value"])
    writer.writeheader()
    for row in storage.user_usage():
        writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v) for k,v in row.items()})
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=usage.csv"})

@app.delete("/admin/usage")
async def retention(request:Request,days:int=90):
    authorize(request)
    if not 1<=days<=3650:
        raise HTTPException(400,"Invalid retention")
    return {"deleted":storage.purge_usage(days)}

@app.put("/admin/keys/{key_id}/role")
async def set_role(key_id:str,request:Request):
    authorize(request)
    if not storage.valid_key(key_id):
        raise HTTPException(404,"Unknown key")
    body=await request.json()
    if not isinstance(body,dict) or body.get("role") not in ("client","observer","metrics"):
        raise HTTPException(400,"Invalid role")
    storage.set_setting("role:"+key_id,body["role"])
    storage.audit("admin","role_update",key_id)
    return {"role":body["role"]}

@app.get("/admin/config/export")
async def export_config(request:Request):
    authorize(request)
    return {"schema":1,"providers":configured(True)}

@app.put("/admin/config/import")
async def import_config(request:Request):
    authorize(request)
    try:
        body=await request.json()
        if not isinstance(body,dict) or body.get("schema")!=1 or set(body)!={"schema","providers"}:
            raise ValueError()
        raw=json.dumps(body["providers"],allow_nan=False)
        configured(True,override=raw)
    except (ValueError,TypeError,HTTPException):
        raise HTTPException(400,"Invalid configuration")
    storage.set_setting("providers",raw)
    response_cache.clear()
    await asyncio.to_thread(distributed.invalidate)
    storage.audit("admin","config_import")
    return {"saved":True}

@app.get("/admin/audit")
async def audit_events(request:Request,limit:int=100):
    authorize(request)
    return storage.audit_page(max(1,min(limit,1000)))

@app.get("/admin/metrics")
async def metrics(request:Request):
    authorize(request,scope="metrics")
    import re
    from fastapi.responses import PlainTextResponse
    lines=[]
    for name,value in storage.snapshot().items():
        if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*",name):
            lines.append("omniai_"+name+" "+str(value))
    return PlainTextResponse("\n".join(lines)+"\n",media_type="text/plain; version=0.0.4")

@app.get("/admin/stats")
async def stats(request: Request):
    authorize(request,scope="read")
    return storage.snapshot()

@app.get("/admin/providers")
async def provider_status(request: Request):
    authorize(request,scope="read")
    providers = configured(True)
    disabled = storage.disabled_providers()
    return [{**row, 'id':provider_id(p), 'enabled':provider_id(p) not in disabled} for p,row in zip(providers,routing.report(providers))]

@app.get("/admin", response_class=HTMLResponse)
async def dashboard():
    return Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")

async def proxy(request, protocol):
    principal = authorize(request, admin=False)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected JSON object")
    if "stream" in body and type(body["stream"]) is not bool:
        raise HTTPException(400, "Invalid stream flag")
    model = body.get("model", "auto")
    if not isinstance(model,str) or not model:
        raise HTTPException(400,"Invalid model")
    candidates = [p for p in configured() if (p.get("protocol","openai")==protocol or (p.get("allow_translation") is True)) and model in ("auto",p["model"],p.get("alias"))]
    privacy=request.headers.get("x-gateway-privacy","standard")
    if privacy not in ("standard","private"):
        raise HTTPException(400,"Invalid privacy policy")
    if privacy=="private" or os.getenv("GATEWAY_PRIVATE_ONLY")=="1":
        candidates=[p for p in candidates if p.get("private") is True]
    if protocol=="responses":
        candidates=[p for p in configured() if p.get("protocol","openai")=="openai" and p.get("responses") is True and model in ("auto",p["model"],p.get("alias")) and (not (privacy=="private" or os.getenv("GATEWAY_PRIVATE_ONLY")=="1") or p.get("private") is True)]
    candidates=[p for p in candidates if "capabilities" not in p or "chat" in p["capabilities"] or protocol=="responses"]
    candidates=[p for p in candidates if capabilities.compatible(p,body)]
    if principal!="admin":
        policy=json.loads(storage.get_setting("policy:"+principal) or "{}")
        if "models" in policy:
            candidates=[p for p in candidates if p["model"] in policy["models"]]
        if "daily_budget_usd" in policy and storage.daily_cost(principal)>=policy["daily_budget_usd"]*1e9:
            raise HTTPException(429,"Daily estimated budget exhausted")
    if not storage.admit(principal):
        raise HTTPException(429, "Gateway request quota exceeded")
    logging.getLogger("omniai").info(json.dumps({"event":"request_admitted","protocol":protocol}))
    storage.increment("requests")
    storage.user_increment(principal,model,"requests")
    for p in [p for p in routing.order(candidates) for _ in range(1+p.get("retries",0))]:
        target = "responses" if protocol=="responses" else p.get("protocol","openai")
        try:
            if target=="bedrock":
                if protocol!="openai" or body.get("stream"):
                    continue
                payload=provider_adapters.bedrock_request(body)
            elif target in ("gemini","vertex"):
                if protocol!="openai":
                    continue
                payload=provider_adapters.gemini_request(body)
            elif body.get("stream") and protocol!=target:
                payload=translation.convert({**body,"stream":False},protocol,target)
                payload["stream"]=True
                if target=="openai":
                    payload["stream_options"]={"include_usage":True}
            else:
                payload = translation.convert(body,protocol,target)
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
        cache_key=None
        ttl=p.get("cache_ttl_seconds",0)
        if ttl and protocol=="openai" and target=="openai" and not body.get("stream") and privacy=="standard" and os.getenv("GATEWAY_PRIVATE_ONLY")!="1" and not p.get("private") and body.get("temperature")==0 and not any(k in body for k in ("tools","functions","tool_choice")):
            generation=await asyncio.to_thread(distributed.generation)
            cache_key=hashlib.sha256(json.dumps([generation,principal,p,body],sort_keys=True).encode()).hexdigest() if generation is not None else None
            if cache_key and os.getenv("GATEWAY_REDIS_URL"):
                shared=await asyncio.to_thread(distributed.get,cache_key)
                if shared is not None:
                    storage.increment("cache_hits")
                    storage.user_increment(principal,p["model"],"cache_hits")
                    return shared
            cached=response_cache.get(cache_key) if not os.getenv("GATEWAY_REDIS_URL") else None
            if cached and cached[0]>time.monotonic():
                storage.increment("cache_hits")
                storage.user_increment(principal,p["model"],"cache_hits")
                return cached[1]
            response_cache.pop(cache_key,None)
        started = time.monotonic()
        storage.increment("attempts")
        storage.user_increment(principal,p["model"],"attempts")
        if target=="bedrock":
            try:
                result=await bedrock_runtime.aconverse(p["model"],p["aws_region"],body,p.get("timeout_seconds",60))
            except (ValueError,TypeError,KeyError):
                continue
            except Exception:
                routing.failure(p)
                storage.increment("fallbacks")
                logging.getLogger("omniai").warning(json.dumps({"event":"bedrock_upstream_failure","provider":provider_id(p)}))
                continue
            routing.success(p,time.monotonic()-started)
            accounting.record(result.get("usage",{}),p,principal)
            storage.increment("accepted")
            return result
        token = os.environ.get(p["key_env"], "")
        headers = {}
        if target == "anthropic":
            headers["anthropic-version"] = request.headers.get("anthropic-version","2023-06-01")
            if token:
                headers["x-api-key"] = token
            if request.headers.get("anthropic-beta"):
                headers["anthropic-beta"] = request.headers["anthropic-beta"]
        elif target=="gemini":
            if token:
                headers["x-goog-api-key"]=token
        elif token:
            headers["Authorization"] = "Bearer " + token
        suffix = ("/models/"+quote(p["model"],safe="")+(":streamGenerateContent?alt=sse" if body.get("stream") else ":generateContent")) if target in ("gemini","vertex") else {"anthropic":"/messages","openai":"/chat/completions","responses":"/responses"}[target]
        upstream_url=p["base_url"].rstrip("/") + suffix
        if p.get("azure_api_version"):
            if target!="openai":
                continue
            headers.pop("Authorization",None)
            if token:
                headers["api-key"]=token
            upstream_url=p["base_url"].rstrip("/")+"/openai/deployments/"+quote(p["model"],safe="")+suffix+"?api-version="+p["azure_api_version"]
        client = httpx.AsyncClient(timeout=p.get("timeout_seconds",60), follow_redirects=False)
        try:
            upstream = client.build_request("POST", upstream_url, json=payload if target in ("gemini","vertex") else {**payload,"model":p["model"]}, headers=headers)
            response = await client.send(upstream, stream=True)
        except httpx.RequestError:
            await client.aclose()
            routing.failure(p)
            logging.getLogger("omniai").warning(json.dumps({"event":"upstream_retry_or_fallback","provider":provider_id(p)}))
            storage.increment("fallbacks")
            continue
        if response.status_code in (408,429,500,502,503,504):
            await response.aclose()
            await client.aclose()
            routing.failure(p)
            storage.increment("fallbacks")
            continue
        if not response.is_success:
            await response.aclose()
            await client.aclose()
            raise HTTPException(response.status_code, "Upstream rejected request")
        routing.success(p, time.monotonic()-started)
        if body.get("stream"):
            async def chunks():
                meter = accounting.SSEUsage()
                try:
                    async def metered():
                        async for chunk in response.aiter_bytes():
                            meter.feed(chunk)
                            yield chunk
                    if target in ("gemini","vertex"):
                        async for chunk in provider_adapters.gemini_stream(response,p["model"],meter.usage):
                            yield chunk
                    else:
                        async for chunk in stream_translation.convert(metered(),target,protocol,p["model"]):
                            yield chunk
                finally:
                    await response.aclose()
                    await client.aclose()
                    accounting.record(meter.usage,p,principal)
            storage.increment("accepted")
            return StreamingResponse(chunks(), media_type="text/event-stream")
        try:
            await response.aread()
            try:
                result = response.json()
            except ValueError:
                raise HTTPException(502,"Invalid upstream JSON")
            if target in ("gemini","vertex"):
                try:
                    result=provider_adapters.gemini_response(result,p["model"])
                except (ValueError,KeyError,TypeError,AttributeError):
                    raise HTTPException(502,"Unsupported Gemini response")
            usage = result.get("usage", {}) if isinstance(result, dict) else {}
            accounting.record(usage,p,principal)
            storage.increment("accepted")
            try:
                converted=result if target in ("gemini","vertex") else translation.response(result,target,protocol)
                if cache_key and isinstance(converted,dict) and len(json.dumps(converted))<=262144:
                    if os.getenv("GATEWAY_REDIS_URL"):
                        await asyncio.to_thread(distributed.put,cache_key,converted,ttl)
                    else:
                        response_cache[cache_key]=(time.monotonic()+ttl,converted)
                    while len(response_cache)>128:
                        response_cache.popitem(last=False)
                logging.getLogger("omniai").info(json.dumps({"event":"upstream_success","provider":provider_id(p),"elapsed_ms":round((time.monotonic()-started)*1000)}))
                return converted
            except (ValueError, KeyError, TypeError):
                raise HTTPException(502,"Unsupported upstream response")
        finally:
            await response.aclose()
            await client.aclose()
    storage.increment("unavailable")
    raise HTTPException(503, "No configured provider available")

@app.post("/v1/chat/completions")
async def chat(request: Request):
    return await proxy(request,"openai")

@app.post("/v1/messages")
async def messages(request: Request):
    return await proxy(request,"anthropic")

@app.post("/v1/responses")
async def responses(request: Request):
    return await proxy(request,"responses")

def precharge_specialized(provider,principal,policy,capability,body):
    if "daily_budget_usd" not in policy:
        return provider
    try:
        amount=budget.estimate(provider,capability,body)
        limit=budget.nanos(policy["daily_budget_usd"],1)
    except (ValueError,TypeError,KeyError,ArithmeticError):
        raise HTTPException(403,"No reliable configured cost estimate")
    hold=storage.reserve_budget(principal,amount,limit)
    if hold is None:
        raise HTTPException(429,"Daily budget exceeded")
    # Charge the configured estimate before dispatch; uncertain failures remain charged.
    if not storage.settle_budget(hold,provider["model"],amount):
        raise HTTPException(503,"Budget settlement unavailable")
    return {k:(0 if "_usd_per_" in k else v) for k,v in provider.items()}

SPECIALIZED={"embeddings":"/embeddings","images":"/images/generations","rerank":"/rerank","audio_speech":"/audio/speech"}

async def specialized(request,capability):
    principal=authorize(request,admin=False)
    try:
        body=await request.json()
        if not isinstance(body,dict) or not isinstance(body.get("model","auto"),str):
            raise ValueError()
    except ValueError:
        raise HTTPException(400,"Invalid JSON request")
    privacy=request.headers.get("x-gateway-privacy","standard")
    if privacy not in ("standard","private"):
        raise HTTPException(400,"Invalid privacy policy")
    model=body.get("model","auto")
    providers=[p for p in configured() if p.get("protocol","openai")=="openai" and not p.get("azure_api_version") and capability in p.get("capabilities",[]) and model in ("auto",p["model"],p.get("alias"))]
    if privacy=="private" or os.getenv("GATEWAY_PRIVATE_ONLY")=="1":
        providers=[p for p in providers if p.get("private") is True]
    policy={}
    if principal!="admin":
        policy=json.loads(storage.get_setting("policy:"+principal) or "{}")
        if "models" in policy:
            providers=[p for p in providers if p["model"] in policy["models"]]

    if not storage.admit(principal):
        raise HTTPException(429,"Gateway request quota exceeded")
    storage.increment("requests")
    storage.user_increment(principal,model,"requests")
    for p in routing.order(providers):
        p=precharge_specialized(p,principal,policy,capability,body)
        token=os.getenv(p["key_env"],"")
        headers={"Authorization":"Bearer "+token} if token else {}
        storage.increment("attempts")
        storage.user_increment(principal,p["model"],"attempts")
        started=time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=p.get("timeout_seconds",60),follow_redirects=False) as client:
                result=await client.post(p["base_url"].rstrip("/")+SPECIALIZED[capability],json={**body,"model":p["model"]},headers=headers)
        except httpx.RequestError:
            routing.failure(p)
            storage.increment("fallbacks")
            continue
        if result.status_code in (408,429,500,502,503,504):
            routing.failure(p)
            storage.increment("fallbacks")
            continue
        if not result.is_success:
            raise HTTPException(result.status_code,"Upstream rejected request")
        routing.success(p,time.monotonic()-started)
        storage.increment("accepted")
        if capability=="audio_speech":
            accounting.record_units(p,principal,"speech_characters",len(body.get("input","")) if isinstance(body.get("input"),str) else 0,"speech_usd_per_character")
            media=result.headers.get("content-type","application/octet-stream").split(";")[0]
            if not (media.startswith("audio/") or media=="application/octet-stream"):
                raise HTTPException(502,"Unexpected audio response")
            return Response(result.content,media_type=media)
        try:
            data=result.json()
        except ValueError:
            raise HTTPException(502,"Invalid upstream JSON")
        if isinstance(data,dict):
            accounting.record(data.get("usage",{}),p,principal)
            if capability=="images" and isinstance(data.get("data"),list):
                accounting.record_units(p,principal,"generated_images",len(data["data"]),"image_usd_per_unit")
        if capability=="rerank":
            accounting.record_units(p,principal,"rerank_requests",1,"rerank_usd_per_request")
        return data
    storage.increment("unavailable")
    raise HTTPException(503,"No compatible provider available")

@app.post("/v1/embeddings")
async def embeddings(request:Request):
    return await specialized(request,"embeddings")

@app.post("/v1/images/generations")
async def images(request:Request):
    return await specialized(request,"images")

@app.post("/v1/rerank")
async def rerank(request:Request):
    return await specialized(request,"rerank")

@app.post("/v1/audio/speech")
async def speech(request:Request):
    return await specialized(request,"audio_speech")

@app.get("/admin/discovery")
async def discover_models(request:Request):
    authorize(request)
    results=[]
    seen=set()
    async with httpx.AsyncClient(timeout=10,follow_redirects=False) as client:
        for p in configured(True):
            identity=(p["base_url"],p["key_env"],p.get("protocol","openai"))
            if identity in seen:
                continue
            seen.add(identity)
            token=os.getenv(p["key_env"],"")
            headers=({"x-api-key":token,"anthropic-version":"2023-06-01"} if identity[2]=="anthropic" else {"Authorization":"Bearer "+token}) if token else {}
            try:
                if identity[2]=="gemini":
                    headers={"x-goog-api-key":token} if token else {}
                if p.get("azure_api_version"):
                    results.append({"provider":provider_id(p),"models":[p["model"]],"source":"configured deployment"})
                    continue
                response=await client.get(p["base_url"].rstrip("/")+"/models",headers=headers)
                response.raise_for_status()
                data=response.json()
                if identity[2]=="gemini":
                    models=[m["name"].removeprefix("models/") for m in data.get("models",[]) if isinstance(m,dict) and isinstance(m.get("name"),str) and "generateContent" in m.get("supportedGenerationMethods",[])]
                else:
                    models=[m["id"] for m in data.get("data",[]) if isinstance(m,dict) and isinstance(m.get("id"),str)]
                results.append({"provider":provider_id(p),"models":models})
            except (httpx.HTTPError,ValueError,TypeError,AttributeError):
                results.append({"provider":provider_id(p),"error":"Discovery unavailable"})
    return results

@app.post("/v1/audio/transcriptions")
async def transcriptions(request:Request):
    principal=authorize(request,admin=False)
    privacy=request.headers.get("x-gateway-privacy","standard")
    if privacy not in ("standard","private"):
        raise HTTPException(400,"Invalid privacy policy")
    from starlette.datastructures import UploadFile
    async with request.form(max_files=1,max_fields=12,max_part_size=65536) as form:
        upload=form.get("file")
        if not isinstance(upload,UploadFile):
            raise HTTPException(400,"Audio file required")
        audio=await upload.read(25*1024*1024+1)
        if len(audio)>25*1024*1024:
            raise HTTPException(413,"Audio file exceeds 25 MiB")
        model=form.get("model","auto")
        if not isinstance(model,str):
            raise HTTPException(400,"Invalid model")
        providers=[p for p in configured() if p.get("protocol","openai")=="openai" and not p.get("azure_api_version") and "audio_transcription" in p.get("capabilities",[]) and model in ("auto",p["model"],p.get("alias"))]
        if privacy=="private" or os.getenv("GATEWAY_PRIVATE_ONLY")=="1":
            providers=[p for p in providers if p.get("private") is True]
        policy={}
        if principal!="admin":
            policy=json.loads(storage.get_setting("policy:"+principal) or "{}")
            if "models" in policy:
                providers=[p for p in providers if p["model"] in policy["models"]]

        if not storage.admit(principal):
            raise HTTPException(429,"Gateway request quota exceeded")
        storage.increment("requests")
        storage.user_increment(principal,model,"requests")
        fields={k:v for k,v in form.items() if k in ("language","prompt","response_format","temperature") and isinstance(v,str)}
        for p in routing.order(providers):
            p=precharge_specialized(p,principal,policy,"audio_transcription",{})
            token=os.getenv(p["key_env"],"")
            headers={"Authorization":"Bearer "+token} if token else {}
            storage.increment("attempts")
            storage.user_increment(principal,p["model"],"attempts")
            started=time.monotonic()
            try:
                async with httpx.AsyncClient(timeout=p.get("timeout_seconds",60),follow_redirects=False) as client:
                    result=await client.post(p["base_url"].rstrip("/")+"/audio/transcriptions",headers=headers,data={**fields,"model":p["model"]},files={"file":(upload.filename or "audio",audio,upload.content_type or "application/octet-stream")})
            except httpx.RequestError:
                routing.failure(p)
                storage.increment("fallbacks")
                continue
            if result.status_code in (408,429,500,502,503,504):
                routing.failure(p)
                storage.increment("fallbacks")
                continue
            if not result.is_success:
                raise HTTPException(result.status_code,"Upstream rejected request")
            routing.success(p,time.monotonic()-started)
            storage.increment("accepted")
            accounting.record_units(p,principal,"transcription_requests",1,"transcription_usd_per_request")
            media=result.headers.get("content-type","").split(";")[0]
            if media=="application/json":
                try:
                    data=result.json()
                except ValueError:
                    raise HTTPException(502,"Invalid upstream JSON")
                if isinstance(data,dict):
                    accounting.record(data.get("usage",{}),p,principal)
                return data
            return Response(result.content,media_type="text/plain")
        storage.increment("unavailable")
        raise HTTPException(503,"No compatible audio provider available")
