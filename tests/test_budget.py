import storage
import budget

def test_reservations(tmp_path,monkeypatch):
    monkeypatch.delenv("GATEWAY_DATABASE_URL",raising=False)
    monkeypatch.setenv("GATEWAY_DB",str(tmp_path/"budget.db"))
    first=storage.reserve_budget("user",60,100)
    assert first
    assert storage.reserve_budget("user",50,100) is None
    assert storage.settle_budget(first,"model",60)
    assert not storage.settle_budget(first,"model",60)
    assert storage.daily_cost("user")==60
    assert storage.reserve_budget("user",41,100) is None

def test_image_estimate():
    assert budget.estimate({"image_usd_per_unit":0.04},"images",{"n":2})==80000000
