import base64, json, re, datetime
from dataclasses import dataclass
from . import rami_http

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36")


def load_env(path):
    env = {}
    with open(path) as f:
        for line in f:
            m = re.match(r"^export (\w+)='(.*)'\s*$", line)
            if m:
                env[m.group(1)] = m.group(2)
    return env


def decode_uid(ecomtoken):
    payload = ecomtoken.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))["id"]


def build_headers(env):
    h = {
        "ecomtoken": env["RL_ECOMTOKEN"],
        "cookie": env["RL_COOKIE"],
        "accept": "application/json, text/plain, */*",
        "content-type": "application/json;charset=UTF-8",
        "locale": "he",
        "origin": "https://www.rami-levy.co.il",
        "referer": "https://www.rami-levy.co.il/",
        "user-agent": UA,
    }
    # www-api cart/delete requires Authorization: Bearer (RL_AUTH), separate from ecomtoken.
    auth = (env.get("RL_AUTH") or "").strip()
    if auth:
        h["authorization"] = auth if auth.lower().startswith("bearer ") else f"Bearer {auth}"
    return h


def fetch_customer_state(uid, headers, http):
    url = f"https://www-api.rami-levy.co.il/api/v2/site/clubs/customer/{uid}"
    return rami_http.get_json(url, headers, client=http)


def _supply_at(offset_days=2):
    d = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=offset_days)
    return d.strftime("%Y-%m-%dT00:00:00.000Z")


@dataclass
class Session:
    ecomtoken: str
    cookie: str
    uid: int
    store: str
    supply_at: str
    headers: dict

    @classmethod
    def from_env(cls, env_path, http=None, supply_at_offset_days=2):
        env = load_env(env_path)
        headers = build_headers(env)
        uid = decode_uid(env["RL_ECOMTOKEN"])
        cust = fetch_customer_state(uid, headers, http)
        store = resolve_store(cust)
        return cls(env["RL_ECOMTOKEN"], env["RL_COOKIE"], uid, store,
                   _supply_at(supply_at_offset_days), headers)


def resolve_store(cust):
    """Prefer deliveryTimesCustomer.store_id; fall back to user.store_id.

    deliveryTimesCustomer is null when no delivery slot is currently selected
    (e.g. after checkout / cleared slot) — auth still works, store lives on user.
    """
    dtc = cust.get("deliveryTimesCustomer") or {}
    store = dtc.get("store_id")
    if store is None:
        store = (cust.get("user") or {}).get("store_id")
    if store is None:
        raise RuntimeError(
            "no store_id on customer (deliveryTimesCustomer and user both empty)")
    return str(store)
