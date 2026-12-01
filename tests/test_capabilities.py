from capabilities import required,compatible,estimated_tokens

def test_pdf_capability():
    body={"messages":[{"role":"user","content":[{"type":"file"}]}]}
    assert required(body)=={"pdf"}
    assert not compatible({"capabilities":["chat"]},body)
    assert compatible({"capabilities":["chat","pdf"]},body)
    assert estimated_tokens(body) is None

def test_context_limit():
    body={"messages":[{"role":"user","content":"hello"}],"max_tokens":100}
    assert not compatible({"context_window":50},body)
    assert compatible({"context_window":1000},body)

def test_anthropic_schema():
    assert "structured_output" in required({"output_config":{"format":{}}})
