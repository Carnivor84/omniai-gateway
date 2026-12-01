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
    if body.get("stream") or set(body)-{"model","messages","stream","temperature","top_p","max_tokens","max_completion_tokens"}:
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
            elif p["type"] in ("video_url","image_url"):
                url=p[p["type"]]["url"]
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
