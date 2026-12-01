import json
import time

def frame(data,event=None):
    return ((("event: "+event+"\n") if event else "")+"data: "+json.dumps(data,ensure_ascii=False)+"\n\n").encode()

async def events(chunks):
    buf=b""
    async for chunk in chunks:
        buf+=chunk
        while b"\n" in buf:
            line,buf=buf.split(b"\n",1)
            if line.startswith(b"data:"):
                raw=line[5:].strip()
                if raw==b"[DONE]":
                    return
                yield json.loads(raw)
        if len(buf)>4*1024*1024:
            raise ValueError("SSE event too large")

async def convert(chunks,source,target,model):
    if source==target:
        async for chunk in chunks:
            yield chunk
        return
    if source=="anthropic":
        ident="gateway"
        tools={}
        usage={}
        finish=None
        def chunk(delta,reason=None):
            return frame({"id":ident,"object":"chat.completion.chunk","created":int(time.time()),"model":model,"choices":[{"index":0,"delta":delta,"finish_reason":reason}]})
        async for e in events(chunks):
            kind=e.get("type")
            if kind=="message_start":
                ident=e["message"]["id"]
                usage.update(e["message"].get("usage",{}))
                yield chunk({"role":"assistant","content":""})
            elif kind=="content_block_start":
                b=e["content_block"]
                if b["type"]=="tool_use":
                    i=len(tools)
                    tools[e["index"]]=i
                    yield chunk({"tool_calls":[{"index":i,"id":b["id"],"type":"function","function":{"name":b["name"],"arguments":json.dumps(b["input"]) if b.get("input") else ""}}]})
                elif b["type"]=="text":
                    if b.get("text"):
                        yield chunk({"content":b["text"]})
                else:
                    raise ValueError("Unsupported streaming block")
            elif kind=="content_block_delta":
                d=e["delta"]
                if d["type"]=="text_delta":
                    yield chunk({"content":d["text"]})
                elif d["type"]=="input_json_delta":
                    yield chunk({"tool_calls":[{"index":tools[e["index"]],"function":{"arguments":d["partial_json"]}}]})
                else:
                    raise ValueError("Unsupported delta")
            elif kind=="message_delta":
                usage.update(e.get("usage",{}))
                finish={"end_turn":"stop","stop_sequence":"stop","max_tokens":"length","tool_use":"tool_calls"}[e["delta"]["stop_reason"]]
            elif kind=="message_stop":
                yield chunk({},finish or "stop")
                a,b=usage.get("input_tokens",0),usage.get("output_tokens",0)
                yield frame({"id":ident,"object":"chat.completion.chunk","created":int(time.time()),"model":model,"choices":[],"usage":{"prompt_tokens":a,"completion_tokens":b,"total_tokens":a+b}})
                yield b"data: [DONE]\n\n"
                return
            elif kind=="error":
                raise ValueError("Upstream stream error")
        raise ValueError("Incomplete upstream stream")
    else:
        started=False
        blocks={}
        usage={}
        finish=None
        def emit(kind,**fields):
            return frame({"type":kind,**fields},kind)
        async for e in events(chunks):
            if e.get("error"):
                raise ValueError("Upstream stream error")
            usage.update(e.get("usage") or {})
            if not started:
                started=True
                yield emit("message_start",message={"id":e.get("id","gateway"),"type":"message","role":"assistant","model":model,"content":[],"stop_reason":None,"stop_sequence":None,"usage":{"input_tokens":usage.get("prompt_tokens",0),"output_tokens":0}})
            for c in e.get("choices",[]):
                if c.get("index",0)!=0:
                    raise ValueError("Multiple choices unsupported")
                d=c.get("delta",{})
                if d.get("content"):
                    if "text" not in blocks:
                        blocks["text"]=len(blocks)
                        yield emit("content_block_start",index=blocks["text"],content_block={"type":"text","text":""})
                    yield emit("content_block_delta",index=blocks["text"],delta={"type":"text_delta","text":d["content"]})
                for t in d.get("tool_calls",[]):
                    k=t["index"]
                    f=t.get("function",{})
                    if k not in blocks:
                        blocks[k]=len(blocks)
                        yield emit("content_block_start",index=blocks[k],content_block={"type":"tool_use","id":t["id"],"name":f["name"],"input":{}})
                    if f.get("arguments"):
                        yield emit("content_block_delta",index=blocks[k],delta={"type":"input_json_delta","partial_json":f["arguments"]})
                if c.get("finish_reason"):
                    finish={"stop":"end_turn","length":"max_tokens","tool_calls":"tool_use"}[c["finish_reason"]]
        if not started or not finish:
            raise ValueError("Incomplete upstream stream")
        for i in blocks.values():
            yield emit("content_block_stop",index=i)
        yield emit("message_delta",delta={"stop_reason":finish,"stop_sequence":None},usage={"output_tokens":usage.get("completion_tokens",0)})
        yield emit("message_stop")
