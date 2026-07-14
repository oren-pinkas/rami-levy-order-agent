import pytest

pytestmark = pytest.mark.live


def test_session_and_cart_roundtrip():
    from rami_levy import session, cart
    import httpx
    http = httpx.Client()
    sess = session.Session.from_env("probes/.session.env", http=http)
    assert sess.store == "412"
    cart.clear(sess, http=http)
    c = cart.Cart()
    c.add("374783", "1.00")          # ברוקולי 800גר רמי לוי — verified available at 412
    dead = c.submit_and_diff(sess, http=http)
    assert dead == set()             # item landed, nothing dropped
    cart.clear(sess, http=http)
