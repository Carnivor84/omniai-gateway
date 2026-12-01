import json

def required(body):
    result=set()
    if body.get("response_format"):
        result.add("structured_output")
    if body.get("reasoning_effort") or body.get("thinking"):
        result.add("reasoning")
    for message in body.get("messages",[]):
        if not isinstance(message,dict):
            continue
        parts=message.get("content")
        if not isinstance(parts,list):
            continue
        for part in parts:
            if not isinstance(part,dict):
                continue
            kind=part.get("type")
            if kind in ("image","image_url"):
                result.add("vision")
            elif kind in ("document","file"):
                result.add("pdf")
            elif kind in ("input_audio","audio"):
                result.add("audio_input")
            elif kind in ("video","video_url"):
                result.add("video_input")
    return result

def estimated_tokens(body):
    # Rough text-only estimate; binary media tokenization is provider-specific.
    if required(body)&{"vision","pdf","audio_input","video_input"}:
        return None
    return (len(json.dumps(body,ensure_ascii=False).encode("utf-8"))+2)//3

def compatible(provider,body):
    declared=provider.get("capabilities")
    if declared is not None and not required(body).issubset(declared):
        return False
    estimate=estimated_tokens(body)
    output=body.get("max_completion_tokens",body.get("max_tokens",0))
    if type(output) is not int or output<0:
        output=0
    return estimate is None or not provider.get("context_window") or estimate+output<=provider["context_window"]
