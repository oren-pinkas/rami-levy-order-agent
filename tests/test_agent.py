import json
from rami_levy import agent, llm
from conftest import FakeHttp, FakeResp, FakeProvider


class Sess:
    store, supply_at, headers = (
        "412", "2026-07-16T00:00:00.000Z", {"authorization": "Bearer t"},
    )


def _cart_resp(ids):
    return {"items": [{"id": i, "quantity": 1, "price": 1, "name": f"n{i}"} for i in ids]}


def _cart_routes(cart_handler):
    return {"cart/delete": FakeResp(200, {}), "/api/v2/cart": cart_handler}


def test_run_terminates_on_empty_actions_and_writes_cache(tmp_path):
    cache_path = str(tmp_path / "c.json")
    fake = FakeHttp(_cart_routes(FakeResp(200, _cart_resp([141214, 164854]))))
    provider = FakeProvider([
        llm.ResolveOut(resolved=[llm.Resolved(id=141214, qty="1.00")], unresolved=[]),
        llm.ActionsOut(actions=[]),
    ])
    a = agent.Agent(Sess(), fake, provider, cache_path, {"confidence_threshold": 0.6})
    a.run("broccoli", input_fn=lambda: "looks good", render=lambda *x: None)
    assert json.load(open(cache_path)) == [{"id": 141214, "name": "n141214"}]


def test_run_re_resolves_dead_id_then_terminates(tmp_path):
    cache_path = str(tmp_path / "c.json")
    json.dump([{"id": 99999999, "name": "dead product"}], open(cache_path, "w"))
    # cart POSTs in order: clear verify → iter1 submit (99999999 dropped) → iter2 submit (141214 lands)
    seq = iter([_cart_resp([164854]), _cart_resp([164854]), _cart_resp([141214, 164854])])
    fake = FakeHttp(_cart_routes(lambda body: FakeResp(200, next(seq))))
    fake._routes["/api/catalog"] = FakeResp(200, {"data": [
        {"id": 141214, "name": "n141214", "price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": [412], "gs": {}}]})
    # call order: RESOLVE, iter1 ACTIONS (stall), iter2 PICK, iter2 ACTIONS (terminate)
    provider = FakeProvider([
        llm.ResolveOut(resolved=[llm.Resolved(id=99999999, qty="1.00")], unresolved=[]),
        llm.ActionsOut(actions=[]),
        llm.PickOut(chosen_id=141214, confidence=0.9, reason="replacement"),
        llm.ActionsOut(actions=[]),
    ])
    a = agent.Agent(Sess(), fake, provider, cache_path, {"confidence_threshold": 0.6})
    a.run("dead product", input_fn=lambda: "ok", render=lambda *x: None)
    ids = {e["id"] for e in json.load(open(cache_path))}
    assert 141214 in ids and 99999999 not in ids     # dead pruned, replacement upserted


def test_run_stall_keeps_looping_then_terminates(tmp_path):
    cache_path = str(tmp_path / "c.json")
    fake = FakeHttp(_cart_routes(FakeResp(200, _cart_resp([164854]))))
    # iter1 [] with pending present (stall → continue); iter2 skip removes pending; iter3 [] terminate
    provider = FakeProvider([
        llm.ActionsOut(actions=[]),
        llm.ActionsOut(actions=[llm.Action(type="skip")]),
        llm.ActionsOut(actions=[]),
    ])
    a = agent.Agent(Sess(), fake, provider, cache_path, {"confidence_threshold": 0.6})
    a._force_pending = [{"phrase": "milk", "qty": "1.00",
                         "candidates": [{"id": 7, "name": "milk"}]}]
    a.run("x", input_fn=lambda: "skip", render=lambda *x: None)
    assert json.load(open(cache_path)) == []          # nothing landed, cache unchanged
