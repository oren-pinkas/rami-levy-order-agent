from rami_levy import cart
from conftest import FakeHttp, FakeResp


class Sess:
    store, supply_at, headers = (
        "412", "2026-07-16T00:00:00.000Z",
        {"h": "1", "authorization": "Bearer t"},
    )


def test_add_drop_set_qty_mutate_map():
    c = cart.Cart()
    c.add("141214", "1.00"); c.add("456", "2.00")
    c.set_qty("141214", "3.00"); c.drop("456")
    assert c.items == {"141214": "3.00"}


def _resp(ids_with_qty):
    return {"items": [{"id": i, "quantity": q, "price": 1, "name": f"n{i}"}
                      for i, q in ids_with_qty]}


def test_submit_and_diff_returns_dead_ids():
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, _resp([(141214, 1), (164854, 1)]))})
    c = cart.Cart()
    c.add("141214", "1.00"); c.add("99999999", "1.00")     # 99999999 will be dropped
    dead = c.submit_and_diff(Sess(), http=fake)
    assert dead == {"99999999"}
    body = fake.calls[0][2]
    assert body["store"] == "412" and body["supplyAt"].startswith("2026-07-16")
    assert body["items"] == {"141214": "1.00", "99999999": "1.00"}


def test_classify_separates_user_and_system_by_elimination():
    c = cart.Cart(); c.add("141214", "1.00")
    user, system = c.classify(_resp([(141214, 1), (164854, 1)])["items"])
    assert [u["id"] for u in user] == [141214]
    assert [s["id"] for s in system] == [164854]


def test_clear_deletes_then_posts_empty_map():
    fake = FakeHttp({
        "cart/delete": FakeResp(200, {}),
        "/api/v2/cart": FakeResp(200, _resp([(164854, 1)])),
    })
    cart.clear(Sess(), http=fake)
    assert fake.calls[0][0] == "DELETE" and "cart/delete" in fake.calls[0][1]
    assert fake.calls[1][0] == "POST" and fake.calls[1][2]["items"] == {}


def test_clear_requires_authorization_bearer():
    s = Sess()
    s.headers = {"h": "1"}
    try:
        cart.clear(s, http=FakeHttp({}))
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "RL_AUTH" in str(e)


def test_submit_stashes_last_response_items():
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, _resp([(141214, 1)]))})
    c = cart.Cart(); c.add("141214", "1.00")
    c.submit_and_diff(Sess(), http=fake)
    assert [i["id"] for i in c.last_response_items] == [141214]
