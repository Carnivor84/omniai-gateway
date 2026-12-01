import json
import re

def to_anthropic(messages):
    out=[]
    for m in messages:
        role=m["role"]
        if role=="tool":
            out.append({"role":"user","content":[{"type":"tool_result","tool_use_id":m["tool_call_id"],"content":m["content"]}]})
            continue
        if role not in ("user","assistant"):
            raise ValueError("Unsupported role")
        content=m.get("content")
        blocks=[]
        if isinstance(content,str):
            blocks.append({"type":"text","text":content})
        elif isinstance(content,list):
            for b in content:
                if b["type"]=="text":
                    blocks.append({"type":"text","text":b["text"]})
                elif b["type"]=="image_url":
                    image=b["image_url"]
                    if image.get("detail","auto")!="auto":
                        raise ValueError("Unsupported image detail")
                    url=image["url"]
                    match=re.fullmatch(r"data:(image/(?:png|jpeg|gif|webp));base64,([A-Za-z0-9+/=]+)",url)
                    if match:
                        source={"type":"base64","media_type":match[1],"data":match[2]}
                    elif url.startswith("https://"):
                        source={"type":"url","url":url}
                    else:
                        raise ValueError("Unsupported image URL")
                    blocks.append({"type":"image","source":source})
                elif b["type"]=="file":
                    f=b["file"]
                    match=re.fullmatch(r"data:application/pdf;base64,([A-Za-z0-9+/=]+)",f.get("file_data",""))
                    if not match:
                        raise ValueError("Only inline PDF supported")
                    blocks.append({"type":"document","source":{"type":"base64","media_type":"application/pdf","data":match[1]}})
                else:
                    raise ValueError("Unsupported content")
        elif content is not None:
            raise ValueError("Unsupported content")
        for call in m.get("tool_calls",[]):
            if call["type"]!="function":
                raise ValueError("Unsupported tool")
            args=json.loads(call["function"]["arguments"])
            if not isinstance(args,dict):
                raise ValueError("Expected object arguments")
            blocks.append({"type":"tool_use","id":call["id"],"name":call["function"]["name"],"input":args})
        if not blocks:
            raise ValueError("Empty message")
        if out and out[-1]["role"]==role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role":role,"content":blocks})
    return out

def to_openai(messages):
    out=[]
    for m in messages:
        role=m["role"]
        if role not in ("user","assistant"):
            raise ValueError("Unsupported role")
        if isinstance(m["content"],str):
            out.append(m)
            continue
        parts=[]
        calls=[]
        def flush():
            if parts or calls:
                item={"role":role,"content":list(parts) or None}
                if calls:
                    item["tool_calls"]=list(calls)
                out.append(item)
                parts.clear()
                calls.clear()
        for b in m["content"]:
            kind=b["type"]
            if kind=="text":
                parts.append({"type":"text","text":b["text"]})
            elif kind=="image" and role=="user":
                src=b["source"]
                if src["type"]=="base64":
                    url="data:"+src["media_type"]+";base64,"+src["data"]
                elif src["type"]=="url" and src["url"].startswith("https://"):
                    url=src["url"]
                else:
                    raise ValueError("Unsupported image")
                parts.append({"type":"image_url","image_url":{"url":url}})
            elif kind=="document" and role=="user":
                src=b["source"]
                if src.get("type")!="base64" or src.get("media_type")!="application/pdf" or set(b)-{"type","source"}:
                    raise ValueError("Unsupported document")
                parts.append({"type":"file","file":{"filename":"document.pdf","file_data":"data:application/pdf;base64,"+src["data"]}})
            elif kind=="tool_use" and role=="assistant":
                calls.append({"id":b["id"],"type":"function","function":{"name":b["name"],"arguments":json.dumps(b["input"])}})
            elif kind=="tool_result" and role=="user":
                if b.get("is_error") or not isinstance(b["content"],str):
                    raise ValueError("Unsupported tool result")
                flush()
                out.append({"role":"tool","tool_call_id":b["tool_use_id"],"content":b["content"]})
            else:
                raise ValueError("Unsupported block")
        flush()
    return out

def tools_convert(tools,target):
    result=[]
    for t in tools:
        if target=="anthropic":
            if t["type"]!="function" or set(t)-{"type","function"}:
                raise ValueError("Unsupported tool")
            f=t["function"]
            if set(f)-{"name","description","parameters"}:
                raise ValueError("Unsupported function fields")
            result.append({"name":f["name"],"description":f.get("description",""),"input_schema":f.get("parameters",{"type":"object"})})
        else:
            if set(t)-{"name","description","input_schema"}:
                raise ValueError("Unsupported tool fields")
            result.append({"type":"function","function":{"name":t["name"],"description":t.get("description",""),"parameters":t["input_schema"]}})
    return result
