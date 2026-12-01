import accounting
import storage

def test_stream_usage():
    meter=accounting.SSEUsage()
    meter.feed(b'data: {"message":{"usage":{"input_tokens":10}}}\n')
    meter.feed(b'data: {"usage":{"output_tokens":')
    meter.feed(b'20}}\n')
    assert meter.usage=={"input_tokens":10,"output_tokens":20}

def test_cost(monkeypatch,tmp_path):
    monkeypatch.setenv("GATEWAY_DB",str(tmp_path/"usage.sqlite3"))
    accounting.record({"input_tokens":1000,"output_tokens":500},{"input_usd_per_million":2,"output_usd_per_million":4})
    assert storage.snapshot()["estimated_cost_usd_nanos"]==4000000
