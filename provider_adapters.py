"""Strict non-streaming Gemini adapter for supported chat content."""
import base64

def media(mime,data):
    if not isinstance(mime,str) or not mime.startswith(("audio/","video/","image/","application/pdf")):
        raise ValueError("Unsupported media")
    if not isinstance(data,str) or len(data)>36*1024*1024:
        raise ValueError("Invalid media size")
    base64.b64decode(data,validate=True)
    return {"inlineData":{"mimeType":mime,"data":data}}

def gemini_request(body):
    if set(body)-{"model","messages","stream","temperature","top_p","max_tokens","max_completion_tokens"}:
        raise ValueError("Unsupported Gemini request options")
    contents=[]
    systems=[]
    for m in body["messages"]:
        role=m["role"]
        if role=="system" and not contents and isinstance(m["content"],str):
            systems.append({"text":m["content"]})
            continue
        if role not in ("user","assistant"):
            raise ValueError("Unsupported role")
        parts=[]
        for p in ([{"type":"text","text":m["content"]}] if isinstance(m["content"],str) else m["content"]):
            if p["type"]=="text":
                parts.append({"text":p["text"]})
            elif p["type"]=="input_audio":
                a=p["input_audio"]
                mime={"wav":"audio/wav","mp3":"audio/mpeg"}[a["format"]]
                parts.append(media(mime,a["data"]))
            elif p["type"] in ("video_url","image_url","audio_url"):
                url=p[p["type"]]["url"]
                if not isinstance(url,str) or not url.startswith("data:") or "," not in url:
                    raise ValueError("Only inline media supported")
                head,data=url.split(",",1)
                if not head.startswith("data:") or not head.endswith(";base64"):
                    raise ValueError("Only inline media supported")
                parts.append(media(head[5:-7],data))
            else:
                raise ValueError("Unsupported content")
        contents.append({"role":"model" if role=="assistant" else "user","parts":parts})
    result={"contents":contents}
    if systems:
        result["systemInstruction"]={"parts":systems}
    config={dst:body[src] for src,dst in (("temperature","temperature"),("top_p","topP"),("max_tokens","maxOutputTokens"),("max_completion_tokens","maxOutputTokens")) if src in body}
    if config:
        result["generationConfig"]=config
    return result

def gemini_response(data,model):
    import time
    candidate,=data["candidates"]
    parts=candidate["content"]["parts"]
    if any(set(p)!={"text"} for p in parts):
        raise ValueError("Unsupported response part")
    usage=data.get("usageMetadata",{})
    return {"id":data.get("responseId","gemini"),"object":"chat.completion","created":int(time.time()),"model":model,"choices":[{"index":0,"message":{"role":"assistant","content":"".join(p["text"] for p in parts)},"finish_reason":{"STOP":"stop","MAX_TOKENS":"length"}[candidate["finishReason"]]}],"usage":{"prompt_tokens":usage.get("promptTokenCount",0),"completion_tokens":usage.get("candidatesTokenCount",0),"total_tokens":usage.get("totalTokenCount",0)}}

async def gemini_stream(response,model,usage):
    import json,time,uuid
    ident="chatcmpl-"+uuid.uuid4().hex
    def chunk(delta,finish=None):
        return ("data: "+json.dumps({"id":ident,"object":"chat.completion.chunk","created":int(time.time()),"model":model,"choices":[{"index":0,"delta":delta,"finish_reason":finish}]})+"\n\n").encode()
    yield chunk({"role":"assistant"})
    finished=False
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        data=json.loads(line[5:].strip())
        if "usageMetadata" in data:
            u=data["usageMetadata"]
            usage.update(prompt_tokens=u.get("promptTokenCount",0),completion_tokens=u.get("candidatesTokenCount",0))
        for c in data.get("candidates",[]):
            for p in c.get("content",{}).get("parts",[]):
                if set(p)!={"text"}:
                    raise ValueError("Unsupported streaming part")
                yield chunk({"content":p["text"]})
            if c.get("finishReason"):
                yield chunk({},{"STOP":"stop","MAX_TOKENS":"length"}.get(c["finishReason"],"content_filter"))
                finished=True
    if not finished:
        raise ValueError("Incomplete Gemini stream")
    yield ("data: "+json.dumps({"id":ident,"object":"chat.completion.chunk","model":model,"choices":[],"usage":{**usage,"total_tokens":sum(usage.values())}})+"\n\n").encode()
    yield b"data: [DONE]\n\n"

def bedrock_request(body):
    g=gemini_request(body)
    if body.get("stream"):
        raise ValueError("Bedrock streaming not supported")
    messages=[]
    for m in g["contents"]:
        parts=[]
        for p in m["parts"]:
            if "text" in p:
                parts.append(p)
            else:
                d=p["inlineData"]
                kind,fmt=d["mimeType"].split("/",1)
                if kind not in ("image","video"):
                    raise ValueError("Unsupported Bedrock media")
                parts.append({kind:{"format":{"jpeg":"jpeg","quicktime":"mov"}.get(fmt,fmt),"source":{"bytes":base64.b64decode(d["data"])}}})
        messages.append({"role":"assistant" if m["role"]=="model" else "user","content":parts})
    result={"messages":messages}
    if "systemInstruction" in g:
        result["system"]=g["systemInstruction"]["parts"]
    if "generationConfig" in g:
        result["inferenceConfig"]={("maxTokens" if k=="maxOutputTokens" else k):v for k,v in g["generationConfig"].items()}
    return result

def bedrock_response(data,model):
    u=data["usage"]
    return gemini_response({"candidates":[{"content":{"parts":data["output"]["message"]["content"]},"finishReason":{"end_turn":"STOP","max_tokens":"MAX_TOKENS","stop_sequence":"STOP"}[data["stopReason"]]}],"usageMetadata":{"promptTokenCount":u["inputTokens"],"candidatesTokenCount":u["outputTokens"],"totalTokenCount":u["totalTokens"]}},model)
