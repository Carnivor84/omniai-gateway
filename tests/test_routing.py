import routing

def test_cost(monkeypatch):
    monkeypatch.setenv("GATEWAY_ROUTING","cost")
    a={"base_url":"https://a.example","model":"a","key_env":"A","cost_rank":2}
    b={"base_url":"https://b.example","model":"b","key_env":"B","cost_rank":1}
    assert routing.order([a,b])==[b,a]

def test_circuit():
    p={"base_url":"https://c.example","model":"c","key_env":"C"}
    for _ in range(3):
        routing.failure(p)
    assert routing.order([p])==[]
    routing.success(p,0.1)
    assert routing.order([p])==[p]
