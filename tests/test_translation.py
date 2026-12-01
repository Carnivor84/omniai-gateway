import pytest
import translation

def test_openai_to_anthropic():
    body={"messages":[{"role":"system","content":"Be brief"},{"role":"user","content":"Hello"}]}
    out=translation.convert(body,"openai","anthropic")
    assert out["system"]=="Be brief"
    assert out["max_tokens"]==1024
    assert out["messages"]==[{"role":"user","content":"Hello"}]

def test_reject_stream():
    with pytest.raises(ValueError):
        translation.convert({"stream":True},"openai","anthropic")

def test_reject_tools():
    with pytest.raises(ValueError):
        translation.convert({"tools":[]},"anthropic","openai")

def test_anthropic_to_openai():
    out=translation.convert({"system":"Brief","messages":[{"role":"user","content":"Hi"}]},"anthropic","openai")
    assert out["messages"][0]=={"role":"system","content":"Brief"}
