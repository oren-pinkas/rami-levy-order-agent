from rami_levy import llm
from conftest import FakeProvider


def test_resolve_returns_parsed_model():
    out = llm.ResolveOut(resolved=[llm.Resolved(id=141214, qty="1.00")], unresolved=[])
    provider = FakeProvider([out])
    r = llm.resolve("broccoli", [{"id": 141214, "name": "broccoli"}], provider)
    assert r.resolved[0].id == 141214 and r.unresolved == []


def test_pick_returns_chosen_id_and_confidence():
    out = llm.PickOut(chosen_id=443167, confidence=0.9, reason="match")
    provider = FakeProvider([out])
    r = llm.pick("broccoli", "1.00", [{"id": 443167, "name": "broccoli"}], provider)
    assert r.chosen_id == 443167 and r.confidence == 0.9


def test_actions_returns_typed_list_including_empty():
    provider = FakeProvider([llm.ActionsOut(actions=[])])
    r = llm.actions([], [], "looks good", provider)
    assert r.actions == []
    p2 = FakeProvider([llm.ActionsOut(actions=[llm.Action(type="drop", ref=141214)])])
    r2 = llm.actions([], [], "drop the broccoli", p2)
    assert r2.actions[0].type == "drop" and r2.actions[0].ref == 141214
