from rami_levy import cache


def test_load_save_roundtrip(tmp_path):
    p = str(tmp_path / "c.json")
    cache.save(p, [{"id": 1, "name": "a"}])
    assert cache.load(p) == [{"id": 1, "name": "a"}]


def test_load_missing_returns_empty(tmp_path):
    assert cache.load(str(tmp_path / "nope.json")) == []


def test_upsert_appends_new_and_refreshes_existing_name():
    entries = [{"id": 1, "name": "old"}, {"id": 2, "name": "b"}]
    landed = [{"id": 1, "name": "new"}, {"id": 3, "name": "c"}]
    out = cache.upsert_and_prune(entries, landed, dead_ids=set())
    by_id = {e["id"]: e["name"] for e in out}
    assert by_id == {1: "new", 2: "b", 3: "c"}


def test_prune_removes_dead_ids():
    entries = [{"id": 1, "name": "a"}, {"id": 99, "name": "dead"}]
    out = cache.upsert_and_prune(entries, landed=[], dead_ids={99})
    assert [e["id"] for e in out] == [1]


def test_prune_takes_priority_over_upsert():
    entries = [{"id": 1, "name": "a"}]
    out = cache.upsert_and_prune(entries, landed=[{"id": 1, "name": "x"}], dead_ids={1})
    assert out == []
