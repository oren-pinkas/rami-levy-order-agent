import pytest
from rami_levy import rami_http
from conftest import FakeHttp, FakeResp


def test_post_json_returns_parsed_payload():
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, {"items": [], "price": 0})})
    out = rami_http.post_json("https://x/api/v2/cart", {}, {}, client=fake)
    assert out == {"items": [], "price": 0}


def test_post_json_raises_on_non_200():
    fake = FakeHttp({"/api/v2/cart": FakeResp(403, None, text="<html>blocked</html>")})
    with pytest.raises(RuntimeError, match="403"):
        rami_http.post_json("https://x/api/v2/cart", {}, {}, client=fake)


def test_post_json_raises_on_non_json():
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, None, text="not json")})
    with pytest.raises(RuntimeError, match="non-JSON"):
        rami_http.post_json("https://x/api/v2/cart", {}, {}, client=fake)
