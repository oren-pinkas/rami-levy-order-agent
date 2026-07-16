import base64, json
from rami_levy import session
from conftest import FakeHttp, FakeResp


def _jwt(payload):
    def b64(o):
        return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    return b64({"alg": "HS256"}) + "." + b64(payload) + ".sig"


def test_load_env_parses_export_lines(tmp_path):
    p = tmp_path / "s.env"
    p.write_text("export RL_ECOMTOKEN='abc.def.ghi'\nexport RL_COOKIE='k=v; k2=v2'\n")
    env = session.load_env(str(p))
    assert env == {"RL_ECOMTOKEN": "abc.def.ghi", "RL_COOKIE": "k=v; k2=v2"}


def test_decode_uid_reads_id_claim():
    tok = _jwt({"id": 919291, "email": "x@y.com", "exp": 1789146862})
    assert session.decode_uid(tok) == 919291


def test_build_headers_has_ecomtoken_and_cookie():
    h = session.build_headers({"RL_ECOMTOKEN": "T", "RL_COOKIE": "C"})
    assert h["ecomtoken"] == "T" and h["cookie"] == "C"
    assert h["content-type"].startswith("application/json")
    assert "authorization" not in h


def test_build_headers_adds_bearer_from_rl_auth():
    h = session.build_headers(
        {"RL_ECOMTOKEN": "T", "RL_COOKIE": "C", "RL_AUTH": "tok.tok.tok"})
    assert h["authorization"] == "Bearer tok.tok.tok"


def test_from_env_fetches_store_from_customer_state(tmp_path):
    p = tmp_path / "s.env"
    tok = _jwt({"id": 919291, "exp": 1789146862})
    p.write_text(f"export RL_ECOMTOKEN='{tok}'\nexport RL_COOKIE='C'\n")
    cust = {"deliveryTimesCustomer": {"store_id": 412, "supply_date": "2026-07-15 12:00:00"}}
    fake = FakeHttp({"clubs/customer/919291": FakeResp(200, cust)})
    s = session.Session.from_env(str(p), http=fake)
    assert s.uid == 919291 and s.store == "412"
    assert s.headers["ecomtoken"] == tok


def test_from_env_falls_back_to_user_store_when_dtc_null(tmp_path):
    p = tmp_path / "s.env"
    tok = _jwt({"id": 919291, "exp": 1789146862})
    p.write_text(f"export RL_ECOMTOKEN='{tok}'\nexport RL_COOKIE='C'\n")
    cust = {"deliveryTimesCustomer": None, "user": {"store_id": 412}}
    fake = FakeHttp({"clubs/customer/919291": FakeResp(200, cust)})
    s = session.Session.from_env(str(p), http=fake)
    assert s.store == "412"
