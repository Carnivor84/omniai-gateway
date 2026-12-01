import time

def convert(body, source, target):
    if source == target:
        return body
    allowed={"model","messages","max_tokens","temperature","top_p","stream"}
    if source=="anthropic":
        allowed.add("system")
    if body.get("stream") or set(body)-allowed:
        raise ValueError("Unsupported cross-protocol fields")
    messages=body.get("messages")
    if not isinstance(messages,list) or not messages:
        raise ValueError("Expected messages")
    out={k:v for k,v in body.items() if k not in ("messages","system")}
    converted=[]
    systems=[]
    for m in messages:
        if not isinstance(m,dict) or set(m)!={"role","content"} or not isinstance(m["content"],str):
            raise ValueError("Only plain text messages supported")
        if m["role"]=="system" and source=="openai" and not converted:
            systems.append(m["content"])
        elif m["role"] in ("user","assistant"):
            converted.append(m)
        else:
            raise ValueError("Unsupported role")
    if source=="anthropic" and "system" in body:
        if not isinstance(body["system"],str):
            raise ValueError("Only plain text system supported")
        converted.insert(0,{"role":"system","content":body["system"]})
    if target=="anthropic":
        if systems:
            out["system"]="\n".join(systems)
        out.setdefault("max_tokens",1024)
    out["messages"]=converted
    return out

def response(data, source, target):
    if source==target:
        return data
    u=data.get("usage") or {}
    if source=="anthropic":
        blocks=data["content"]
        if any(b.get("type")!="text" for b in blocks):
            raise ValueError("Unsupported response block")
        reason={"end_turn":"stop","stop_sequence":"stop","max_tokens":"length"}[data["stop_reason"]]
        return {"id":data["id"],"object":"chat.completion","created":int(time.time()),"model":data["model"],"choices":[{"index":0,"message":{"role":"assistant","content":"".join(b["text"] for b in blocks)},"finish_reason":reason}],"usage":{"prompt_tokens":u.get("input_tokens",0),"completion_tokens":u.get("output_tokens",0),"total_tokens":u.get("input_tokens",0)+u.get("output_tokens",0)}}
    choice,=data["choices"]
    m=choice["message"]
    if not isinstance(m.get("content"),str) or m.get("tool_calls"):
        raise ValueError("Unsupported response")
    return {"id":data["id"],"type":"message","role":"assistant","model":data["model"],"content":[{"type":"text","text":m["content"]}],"stop_reason":{"stop":"end_turn","length":"max_tokens"}[choice["finish_reason"]],"stop_sequence":None,"usage":{"input_tokens":u.get("prompt_tokens",0),"output_tokens":u.get("completion_tokens",0)}}
