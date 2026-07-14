from rami_levy import resolver
from conftest import FakeProvider, FakeHttp, FakeResp

_ITEM = {"price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": [412], "gs": {}}


def test_resolve_list_delegates_to_llm():
    out = resolver.llm.ResolveOut(resolved=[], unresolved=[resolver.llm.Unresolved(phrase="x")])
    r = resolver.resolve_list("x", [], FakeProvider([out]))
    assert r.unresolved[0].phrase == "x"


def test_resolve_item_confident_returns_chosen_id():
    fake_http = FakeHttp({"/api/catalog": FakeResp(200, {"data": [
        {"id": 1, "name": "a", **_ITEM},
        {"id": 2, "name": "b", **_ITEM},
        {"id": 3, "name": "c", **_ITEM}]})})
    pick = resolver.llm.PickOut(chosen_id=2, confidence=0.9, reason="ok")
    r = resolver.resolve_item("phrase", "1.00", "412", fake_http,
                              FakeProvider([pick]), threshold=0.6)
    assert r["chosen_id"] == 2 and r["candidates"] == []


def test_resolve_item_low_confidence_keeps_top3_candidates():
    cands_raw = {"data": [{"id": i, "name": f"n{i}", **_ITEM} for i in (1, 2, 3)]}
    fake_http = FakeHttp({"/api/catalog": FakeResp(200, cands_raw)})
    pick = resolver.llm.PickOut(chosen_id=None, confidence=0.2, reason="unsure")
    r = resolver.resolve_item("p", "1.00", "412", fake_http,
                              FakeProvider([pick]), threshold=0.6)
    assert r["chosen_id"] is None and len(r["candidates"]) == 3
