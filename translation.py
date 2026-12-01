import time
import advanced_translation as adv

def convert(body, source, target):
    if source == target:
        return body
    body = translate_options(body,source,target)
    if not body.get("stream") and ("tools" in body or any(isinstance(m,dict) and (m.get("tool_calls") or m.get("role")=="tool" or isinstance(m.get("content"),list) and any(isinstance(b,dict) and b.get("type")!="text" for b in m["content"])) for m in body.get("messages",[]))):
        return advanced(body,source,target)
    allowed={"model","messages","max_tokens","temperature","top_p","stream","stop","stop_sequences"}
    if source=="anthropic":
        allowed.add("system")
    allowed.update({"output_config"} if target=="anthropic" else {"response_format"})
    if body.get("stream") or set(body)-allowed:
        raise ValueError("Unsupported cross-protocol fields")
    messages=body.get("messages")
    if not isinstance(messages,list) or not messages:
        raise ValueError("Expected messages")
    out={k:v for k,v in body.items() if k not in ("messages","system")}
    converted=[]
    systems=[]
    for m in messages:
        if not isinstance(m,dict) or set(m)!={"role","content"}:
            raise ValueError("Only plain text messages supported")
        if isinstance(m["content"],list):
            parts=[]
            for b in m["content"]:
                if not isinstance(b,dict) or set(b)!={"type","text"} or b["type"]!="text" or not isinstance(b["text"],str):
                    raise ValueError("Unsupported content block")
                parts.append(b["text"])
            m={**m,"content":"".join(parts)}
        if not isinstance(m["content"],str):
            raise ValueError("Unsupported content")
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
    if source=="openai" and "stop" in out:
        stops=out.pop("stop")
        out["stop_sequences"]=[stops] if isinstance(stops,str) else stops
    elif source=="anthropic" and "stop_sequences" in out:
        out["stop"]=out.pop("stop_sequences")
    out["messages"]=converted
    return out

def response(data, source, target):
    if source==target:
        return data
    u=data.get("usage") or {}
    if source=="anthropic":
        blocks=data["content"]
        if any(b.get("type")=="tool_use" for b in blocks):
            msg,=adv.to_openai([{"role":"assistant","content":blocks}])
            msg["content"]="".join(b["text"] for b in blocks if b["type"]=="text") or None
            return {"id":data["id"],"object":"chat.completion","created":int(time.time()),"model":data["model"],"choices":[{"index":0,"message":msg,"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":u.get("input_tokens",0),"completion_tokens":u.get("output_tokens",0)}}
        if any(b.get("type")!="text" for b in blocks):
            raise ValueError("Unsupported response block")
        reason={"end_turn":"stop","stop_sequence":"stop","max_tokens":"length"}[data["stop_reason"]]
        return {"id":data["id"],"object":"chat.completion","created":int(time.time()),"model":data["model"],"choices":[{"index":0,"message":{"role":"assistant","content":"".join(b["text"] for b in blocks)},"finish_reason":reason}],"usage":{"prompt_tokens":u.get("input_tokens",0),"completion_tokens":u.get("output_tokens",0),"total_tokens":u.get("input_tokens",0)+u.get("output_tokens",0)}}
    choice,=data["choices"]
    m=choice["message"]
    if m.get("tool_calls"):
        msg,=adv.to_anthropic([m])
        return {"id":data["id"],"type":"message","role":"assistant","model":data["model"],"content":msg["content"],"stop_reason":"tool_use","stop_sequence":None,"usage":{"input_tokens":u.get("prompt_tokens",0),"output_tokens":u.get("completion_tokens",0)}}
    if not isinstance(m.get("content"),str):
        raise ValueError("Unsupported response")
    return {"id":data["id"],"type":"message","role":"assistant","model":data["model"],"content":[{"type":"text","text":m["content"]}],"stop_reason":{"stop":"end_turn","length":"max_tokens"}[choice["finish_reason"]],"stop_sequence":None,"usage":{"input_tokens":u.get("prompt_tokens",0),"output_tokens":u.get("completion_tokens",0)}}

def advanced(body,source,target):
    allowed={"model","messages","max_tokens","temperature","top_p","stream","tools","system"}
    allowed.update({"output_config"} if target=="anthropic" else {"response_format"})
    if set(body)-allowed or body.get("stream"):
        raise ValueError("Unsupported advanced fields")
    if not isinstance(body.get("messages"), list) or not body["messages"]:
        raise ValueError("Expected messages")
    messages=list(body["messages"])
    out={k:v for k,v in body.items() if k not in ("messages","tools","system")}
    if source=="openai":
        systems=[]
        while messages and messages[0]["role"]=="system":
            systems.append(messages.pop(0)["content"])
        if systems:
            out["system"]="\n".join(systems)
        out["messages"]=adv.to_anthropic(messages)
        out.setdefault("max_tokens",1024)
    else:
        out["messages"]=adv.to_openai(messages)
        if "system" in body:
            if not isinstance(body["system"],str):
                raise ValueError("Unsupported system")
            out["messages"].insert(0,{"role":"system","content":body["system"]})
    if "tools" in body:
        out["tools"]=adv.tools_convert(body["tools"],target)
    return out

def translate_options(body,source,target):
    out=dict(body)
    if source=="openai" and target=="anthropic" and "response_format" in out:
        fmt=out.pop("response_format")
        if fmt.get("type")!="json_schema":
            raise ValueError("Only strict JSON schema conversion supported")
        schema=fmt["json_schema"]
        if schema.get("strict") is not True or not isinstance(schema.get("schema"),dict):
            raise ValueError("Strict schema required")
        out["output_config"]={"format":{"type":"json_schema","schema":schema["schema"]}}
    elif source=="anthropic" and target=="openai" and "output_config" in out:
        cfg=out.pop("output_config")
        if set(cfg)!={"format"} or cfg["format"].get("type")!="json_schema":
            raise ValueError("Unsupported output configuration")
        out["response_format"]={"type":"json_schema","json_schema":{"name":"gateway_output","strict":True,"schema":cfg["format"]["schema"]}}
    return out
