# Rami Levy Order Agent — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CLI that turns a free-text shopping list into a populated Rami Levy cart via the site's APIs, then hands off to `/checkout` — never touching payment.

**Architecture:** A deterministic orchestrator loop drives three schema-constrained LLM call points (RESOLVE / PICK / ACTIONS). Everything else is pure code: a local cart map posted with replace semantics, a `{id,name}` cache upserted at termination, and a diff-based detector for silently-dropped ids. HTTP via httpx (verified to pass Cloudflare). LLM via the Anthropic Python SDK's `messages.parse()` + Pydantic models.

**Tech Stack:** Python 3.11+, `anthropic`, `pydantic` (v2), `httpx`, `pytest`.

## Global Constraints

- Python ≥ 3.11 (uses `X | None` syntax). Target runtime is 3.12.
- Auth bundle (`ecomtoken` + cookie) lives in gitignored `probes/.session.env`; never commit it. `.gitignore` already excludes it.
- `store` is read from `deliveryTimesCustomer.store_id` (412) at runtime and used for BOTH the catalog `available_in` filter and the cart POST — never hardcode `331`.
- Every cart POST body includes `store`, `isClub:0`, `supplyAt`, `items`, `meta:null`. Omitting `supplyAt` → 504.
- No payment, no checkout completion. Handoff opens `https://www.rami-levy.co.il/he/dashboard/checkout` in the default browser.
- The default LLM provider is the **`claude -p` CLI** (`ClaudeCliProvider`); the Anthropic API (`AnthropicApiProvider`) is a config swap (`config.json: "llm_provider"`). Both enforce output structurally — `--json-schema` for the CLI (verified), `output_format=<Pydantic>` for the API — and both return validated Pydantic instances. Never rely on prompt instructions for the money-adjacent steps.
- Conventional commits: `type: description` where type ∈ `fix|feat|perf`. No scope. Under 72 chars.
- The repo already has: `.gitignore`, `probes/01–10_*.sh` (+ `.py`), `docs/2026-07-13-design.md`. Read the design spec before starting; it is the source of truth for behavior.

## File Structure

```
rami-levy-order-agent/
  pyproject.toml              # deps + pytest config
  config.json                 # model, thresholds, paths
  AGENTS.md                   # source of truth for coding instructions (per convention)
  CLAUDE.md                   # pointer: '@AGENTS.md'
  README.md                   # runbook (added in Task 12)
  src/rami_levy/
    __init__.py
    rami_http.py              # httpx wrapper, DI client, non-JSON/non-200 → error
    session.py                # load .session.env, decode uid, fetch store, build headers
    catalog.py                # project() + search()
    cart.py                   # Cart map, submit_and_diff(), classify(), clear()
    cache.py                  # load/save/upsert_and_prune
    llm.py                    # Pydantic models + LlmProvider seam (ClaudeCli default, AnthropicApi) + resolve/pick/actions
    resolver.py               # resolve_list, resolve_item (glues catalog+llm+cache)
    delivery.py               # BypassDelivery (v1)
    agent.py                  # the orchestrator loop
    cli.py                    # entry point, render, prompt, open checkout
  tests/
    conftest.py               # FakeHttp, FakeProvider, fixtures (recorded raw items)
    test_*.py
  cache.json                  # created at runtime (gitignored? NO — cache is user data; track or ignore per Task 1)
```

Each module has one responsibility; `agent.py` is the only place that knows the full loop. Tests inject a fake httpx client and a fake Anthropic client — no network in unit tests.

---

## Phases

The 12 tasks are grouped into 4 phases. **Execute one phase at a time; stop at each phase's checkpoint** (unit tests green + a live validation + reviewer sign-off) before starting the next.

| Phase | Tasks | Deliverable | Checkpoint |
|---|---|---|---|
| **1. Rami-Levy I/O** | T1–T5 | session, catalog search, cart build/clear/diff (no LLM) | live script reproduces probe 04 in Python |
| **2. Resolution (LLM)** | T6–T8 | cache + provider seam (`claude -p` default) + resolver | live script resolves `ברוקולי, חלב` → ids |
| **3. Full loop + CLI** | T9–T11 | orchestrator + interactive CLI → opens checkout | live end-to-end run (CLI-driven broccoli probe) |
| **4. Harden** | T12 | README + gated live smoke test | README accurate, `pytest -m live` passes |

---

### Phase 1 — Rami-Levy I/O (Tasks 1–5)

**Builds:** scaffold, httpx wrapper, session loader, catalog search, cart (build / clear / dead-id diff). **No LLM yet** — pure deterministic HTTP, mirroring what the shell probes already proved.

**Checkpoint (gate before Phase 2):** `pytest` for T1–T5 is green **and** a one-off live script (run against the real APIs with `probes/.session.env`) loads the session (store=412), searches `ברוקולי`, adds one result, confirms the item + the delivery fee land, detects a bogus id as dead, and clears. Reviewer signs off before Phase 2.

---

## Task 1: Project scaffold

**Files:**
- Create: `pyproject.toml`, `config.json`, `AGENTS.md`, `CLAUDE.md`, `src/rami_levy/__init__.py`, `tests/__init__.py`, `tests/conftest.py`
- Modify: `.gitignore` (add `cache.json`, `__pycache__/` already covered)

**Interfaces:**
- Produces: an importable package `rami_levy`, a working `pytest`, shared test fakes (`FakeHttp`, `FakeProvider`) used by all later tasks.

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "rami-levy-order-agent"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["anthropic>=0.40", "httpx>=0.27", "pydantic>=2.6"]

[project.scripts]
rami-levy = "rami_levy.cli:main"

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]
```

- [ ] **Step 2: Write `config.json`**

```json
{
  "llm_provider": "cli",
  "model": "claude-opus-4-8",
  "confidence_threshold": 0.6,
  "supply_at_offset_days": 2,
  "cache_path": "cache.json",
  "session_env_path": "probes/.session.env"
}
```

`llm_provider` is `"cli"` (default, uses `claude -p` on your subscription quota) or `"api"` (Anthropic SDK). `model` is used only when `llm_provider == "api"`; the CLI backend uses whatever `claude` resolves to.

- [ ] **Step 3: Write `AGENTS.md` (source of truth) and `CLAUDE.md` (pointer)**

`AGENTS.md`:
```markdown
# Rami Levy Order Agent

CLI tool: free-text shopping list → Rami Levy cart via APIs → handoff at
`/checkout`. Never touches payment. See `docs/2026-07-13-design.md` for the
full design (the source of truth for behavior).

## Conventions
- Python ≥ 3.11. TDD: write the failing test first.
- Conventional commits: `fix|feat|perf: description` (no scope, <72 chars).
- Never commit secrets. `probes/.session.env` holds the auth bundle and is gitignored.
- `store` comes from `deliveryTimesCustomer.store_id` at runtime — never hardcode.
- All LLM output is schema-enforced via `messages.parse` + Pydantic.
```

`CLAUDE.md`:
```markdown
@AGENTS.md
```

- [ ] **Step 4: Write package markers and `tests/conftest.py`**

`src/rami_levy/__init__.py` and `tests/__init__.py`: empty files.

`tests/conftest.py`:
```python
import json

class FakeResp:
    def __init__(self, status_code=200, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload)
    def json(self):
        if self._payload is None:
            raise ValueError("no JSON")
        return self._payload

class FakeHttp:
    """Mimics the subset of httpx.Client used by rami_http. Records calls;
    returns canned responses keyed by URL substring."""
    def __init__(self, routes=None):
        self._routes = routes or {}   # url_substring -> FakeResp or callable(payload)->FakeResp
        self.calls = []
    def _match(self, method, url, body):
        for key, resp in self._routes.items():
            if key in url:
                self.calls.append((method, url, body))
                return resp(body) if callable(resp) else resp
        raise AssertionError(f"no fake route for {method} {url}")
    def post(self, url, headers=None, json=None, timeout=None):
        return self._match("POST", url, json)
    def get(self, url, headers=None, timeout=None):
        return self._match("GET", url, None)

class FakeProvider:
    """Mimics LlmProvider.call — returns preset model instances in order."""
    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []
    def call(self, system, user_text, out_model, thinking=None):
        self.calls.append((system, user_text, out_model))
        return self._outputs.pop(0)
```

- [ ] **Step 5: Install + verify pytest runs**

Run: `python3 -m pip install -e . pytest && python3 -m pytest -q`
Expected: `no tests ran` (0 tests, no errors). Commit.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml config.json AGENTS.md CLAUDE.md src/ tests/ .gitignore
git commit -m "feat: scaffold package, config, and test fakes"
```

---

## Task 2: `rami_http.py` — httpx wrapper

**Files:**
- Create: `src/rami_levy/rami_http.py`, `tests/test_rami_http.py`

**Interfaces:**
- Produces: `post_json(url, headers, body, client=None) -> dict`, `get_json(url, headers, client=None) -> dict`. Both raise `RuntimeError` on non-200 or non-JSON. When `client` is None they create an `httpx.Client`; tests pass a `FakeHttp`.

- [ ] **Step 1: Write the failing test**

`tests/test_rami_http.py`:
```python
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
```

- [ ] **Step 2: Run — expect ImportError/FAIL**

Run: `python3 -m pytest tests/test_rami_http.py -q`
Expected: collection error / `ModuleNotFoundError: rami_levy.rami_http`.

- [ ] **Step 3: Implement**

`src/rami_levy/rami_http.py`:
```python
import json
import httpx

class RamiHttpError(RuntimeError):
    pass

def _unwrap(resp):
    if resp.status_code != 200:
        raise RamiHttpError(f"HTTP {resp.status_code} from Rami Levy: {resp.text[:120]}")
    try:
        return resp.json()
    except Exception:
        raise RamiHttpError(f"non-JSON response from Rami Levy: {resp.text[:120]}")

def post_json(url, headers, body, client=None):
    own = client is None
    c = client or httpx.Client()
    try:
        resp = c.post(url, headers=headers, json=body, timeout=30.0)
        return _unwrap(resp)
    finally:
        if own:
            c.close()

def get_json(url, headers, client=None):
    own = client is None
    c = client or httpx.Client()
    try:
        resp = c.get(url, headers=headers, timeout=30.0)
        return _unwrap(resp)
    finally:
        if own:
            c.close()
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_rami_http.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/rami_http.py tests/test_rami_http.py
git commit -m "feat: add httpx wrapper with non-200/non-json error handling"
```

---

## Task 3: `session.py` — credentials, uid, store

**Files:**
- Create: `src/rami_levy/session.py`, `tests/test_session.py`

**Interfaces:**
- Produces: `load_env(path) -> dict[str,str]`, `decode_uid(ecomtoken) -> int`, `build_headers(env) -> dict`, `fetch_customer_state(uid, headers, http) -> dict`, and `Session.from_env(env_path, http) -> Session` with attributes `ecomtoken, cookie, uid, store, supply_at, headers`.
- Consumes: `rami_http.get_json`.

- [ ] **Step 1: Write the failing test**

`tests/test_session.py`:
```python
import base64, json
from rami_levy import session
from conftest import FakeHttp, FakeResp

def _jwt(payload):
    def b64(o): return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    return b64({"alg":"HS256"}) + "." + b64(payload) + ".sig"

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
    assert h["ecomtoken"] == "T" and h["cookie"] == "C" and h["content-type"].startswith("application/json")

def test_from_env_fetches_store_from_customer_state(tmp_path):
    p = tmp_path / "s.env"
    tok = _jwt({"id": 919291, "exp": 1789146862})
    p.write_text(f"export RL_ECOMTOKEN='{tok}'\nexport RL_COOKIE='C'\n")
    cust = {"deliveryTimesCustomer": {"store_id": 412, "supply_date": "2026-07-15 12:00:00"}}
    fake = FakeHttp({"clubs/customer/919291": FakeResp(200, cust)})
    s = session.Session.from_env(str(p), http=fake)
    assert s.uid == 919291 and s.store == "412"
    assert s.headers["ecomtoken"] == tok
```

- [ ] **Step 2: Run — expect FAIL (module missing)**

Run: `python3 -m pytest tests/test_session.py -q`
Expected: FAIL / `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`src/rami_levy/session.py`:
```python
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
    return {
        "ecomtoken": env["RL_ECOMTOKEN"],
        "cookie": env["RL_COOKIE"],
        "accept": "application/json, text/plain, */*",
        "content-type": "application/json;charset=UTF-8",
        "locale": "he",
        "origin": "https://www.rami-levy.co.il",
        "referer": "https://www.rami-levy.co.il/",
        "user-agent": UA,
    }

def fetch_customer_state(uid, headers, http):
    url = f"https://www-api.rami-levy.co.il/api/v2/site/clubs/customer/{uid}"
    return rami_http.get_json(url, headers, client=http)

def _supply_at(offset_days=2):
    d = datetime.datetime.utcnow() + datetime.timedelta(days=offset_days)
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
        store = str(cust["deliveryTimesCustomer"]["store_id"])
        return cls(env["RL_ECOMTOKEN"], env["RL_COOKIE"], uid, store,
                   _supply_at(supply_at_offset_days), headers)
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_session.py -q`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/session.py tests/test_session.py
git commit -m "feat: load session, decode uid, fetch store from customer state"
```

---

## Task 4: `catalog.py` — projection + search

**Files:**
- Create: `src/rami_levy/catalog.py`, `tests/test_catalog.py`
- Test fixture: a recorded raw item (from `probes/01_catalog.sh` output).

**Interfaces:**
- Produces: `project(raw, store) -> dict | None` (None if item not available at `store`), and `search(phrase, store, http) -> list[dict]`.
- Consumes: `rami_http.post_json`.

- [ ] **Step 1: Write the failing test**

`tests/test_catalog.py`:
```python
from rami_levy import catalog
from conftest import FakeHttp, FakeResp

BROCCOLI = {
    "id": 443167, "name": "צמד ברוקולי רמי לוי",
    "price": {"price": 18.9},
    "prop": {"by_kilo": 0},
    "department": {"name": "פירות ירקות ופיצוחים"},
    "group": {"name": "ירקות"}, "subGroup": {"name": "ירקות ארוזים"},
    "available_in": [306, 331, 412],
    "gs": {"BrandName": "", "Net_Content": None},
}
FROZEN = {**BROCCOLI, "id": 456, "name": "תפרחות ברוקולי סנפרוסט 800 גרם",
          "department": {"name": "קפוא ומצונן"}, "gs": {"BrandName": "סנפרוסט", "Net_Content": {"text": "800 גרם"}}}

def test_project_returns_9_fields_and_normalizes_empty_brand():
    p = catalog.project(BROCCOLI, "412")
    assert p["id"] == 443167 and p["name"] == "צמד ברוקולי רמי לוי"
    assert p["brand"] is None          # '' house brand → None
    assert p["dept"] == "פירות ירקות ופיצוחים"
    assert p["by_kilo"] is False

def test_project_drops_item_not_available_at_store():
    assert catalog.project(BROCCOLI, "999") is None

def test_project_keeps_brand_and_size():
    p = catalog.project(FROZEN, "412")
    assert p["brand"] == "סנפרוסט" and p["size"] == "800 גרם"

def test_search_projects_and_filters_unavailable():
    raw = {"status": 200, "total": 2, "data": [BROCCOLI, {**FROZEN, "available_in": [999]}]}
    fake = FakeHttp({"/api/catalog": FakeResp(200, raw)})
    out = catalog.search("ברוקולי", "412", http=fake)
    assert [c["id"] for c in out] == [443167]          # frozen dropped (not avail at 412)
    body = fake.calls[0][2]
    assert body == {"q": "ברוקולי", "aggs": 0, "store": "412"}
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_catalog.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/catalog.py`:
```python
from . import rami_http

URL = "https://www.rami-levy.co.il/api/catalog"

def project(raw, store):
    if store not in (raw.get("available_in") or []):
        return None
    gs = raw.get("gs") or {}
    nc = gs.get("Net_Content") or {}
    brand = gs.get("BrandName") or None
    return {
        "id": raw["id"],
        "name": raw["name"],
        "brand": brand,
        "price": (raw.get("price") or {}).get("price"),
        "size": nc.get("text"),
        "dept": (raw.get("department") or {}).get("name"),
        "group": (raw.get("group") or {}).get("name"),
        "subgroup": (raw.get("subGroup") or {}).get("name"),
        "by_kilo": bool((raw.get("prop") or {}).get("by_kilo")),
    }

def search(phrase, store, http=None):
    body = {"q": phrase, "aggs": 0, "store": str(store)}
    # catalog is anonymous — empty headers are fine; httpx sets content-type via json=
    data = rami_http.post_json(URL, {"user-agent": "rami-levy-agent"}, body, client=http)
    out = []
    for raw in data.get("data") or []:
        p = project(raw, str(store))
        if p is not None:
            out.append(p)
    return out
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_catalog.py -q`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/catalog.py tests/test_catalog.py
git commit -m "feat: catalog projection and anonymous search with avail filter"
```

---

## Task 5: `cart.py` — map, diff, elimination

**Files:**
- Create: `src/rami_levy/cart.py`, `tests/test_cart.py`

**Interfaces:**
- Produces: `Cart(items: dict[str,str])` with `add/drop/set_qty`, `submit_and_diff(sess, http) -> set[str]` (returns dead ids AND stashes the response items on `cart.last_response_items`), `classify(response_items) -> (user, system)`, and module fn `clear(sess, http)`.
- Consumes: `session.Session` (uses `sess.store`, `sess.supply_at`, `sess.headers`), `rami_http.post_json`.

- [ ] **Step 1: Write the failing test**

`tests/test_cart.py`:
```python
from rami_levy import cart
from conftest import FakeHttp, FakeResp

class Sess:
    store, supply_at, headers = "412", "2026-07-16T00:00:00.000Z", {"h": "1"}

def test_add_drop_set_qty_mutate_map():
    c = cart.Cart()
    c.add("141214", "1.00"); c.add("456", "2.00")
    c.set_qty("141214", "3.00"); c.drop("456")
    assert c.items == {"141214": "3.00"}

def _resp(ids_with_qty):
    return {"items": [{"id": i, "quantity": q, "price": 1, "name": f"n{i}"} for i, q in ids_with_qty]}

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
    user, system = c.classify(_resp([(141214, 1), (164854, 1)]))
    assert [u["id"] for u in user] == [141214]
    assert [s["id"] for s in system] == [164854]

def test_clear_posts_empty_map():
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, _resp([(164854, 1)]))})
    cart.clear(Sess(), http=fake)
    assert fake.calls[0][2]["items"] == {}
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_cart.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/cart.py`:
```python
from dataclasses import dataclass, field
from . import rami_http

URL = "https://www.rami-levy.co.il/api/v2/cart"

@dataclass
class Cart:
    items: dict = field(default_factory=dict)
    last_response_items: list = field(default_factory=list)

    def add(self, id_, qty="1.00"):  self.items[str(id_)] = qty
    def drop(self, id_):             self.items.pop(str(id_), None)
    def set_qty(self, id_, qty):     self.items[str(id_)] = qty

    def _body(self, sess):
        return {"store": sess.store, "isClub": 0, "supplyAt": sess.supply_at,
                "items": dict(self.items), "meta": None}

    def submit_and_diff(self, sess, http=None):
        body = self._body(sess)
        data = rami_http.post_json(URL, sess.headers, body, client=http)
        self.last_response_items = data.get("items") or []
        returned = {str(i["id"]) for i in self.last_response_items}
        posted = set(self.items.keys())
        return posted - returned

    def classify(self, response_items):
        posted = set(self.items.keys())
        user, system = [], []
        for it in response_items:
            (user if str(it["id"]) in posted else system).append(it)
        return user, system

def clear(sess, http=None):
    body = {"store": sess.store, "isClub": 0, "supplyAt": sess.supply_at,
            "items": {}, "meta": None}
    return rami_http.post_json(URL, sess.headers, body, client=http)
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_cart.py -q`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/cart.py tests/test_cart.py
git commit -m "feat: cart map with diff dead-id detection and elimination classify"
```

---

### Phase 2 — Resolution / LLM (Tasks 6–8)

**Builds:** cache upsert/prune, the LLM provider seam (`ClaudeCliProvider` via `claude -p --json-schema` default; `AnthropicApiProvider` swap), and the resolver (cache hit → LLM pick from real catalog candidates). Still no cart loop — resolution only.

**Checkpoint (gate before Phase 3):** `pytest` for T6–T8 is green **and** a live script resolves a small list (e.g. `ברוקולי, חלב`) end-to-end via `claude -p`, printing each phrase → chosen id + name (cache misses go through the real catalog search). Reviewer signs off.

---

## Task 6: `cache.py` — upsert + prune

**Files:**
- Create: `src/rami_levy/cache.py`, `tests/test_cache.py`

**Interfaces:**
- Produces: `load(path) -> list[dict]`, `save(path, entries)`, `upsert_and_prune(entries, landed, dead_ids) -> list[dict]` where `landed` is a list of `{"id": int, "name": str}` and `dead_ids` is a set of ints.

- [ ] **Step 1: Write the failing test**

`tests/test_cache.py`:
```python
from rami_levy import cache

def test_load_save_roundtrip(tmp_path):
    p = str(tmp_path / "c.json")
    cache.save(p, [{"id": 1, "name": "a"}])
    assert cache.load(p) == [{"id": 1, "name": "a"}]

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
    assert out == []                       # dead wins even if also in landed
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_cache.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/cache.py`:
```python
import json

def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return []

def save(path, entries):
    with open(path, "w") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

def upsert_and_prune(entries, landed, dead_ids):
    dead = {int(d) for d in dead_ids}
    by_id = {int(e["id"]): {"id": int(e["id"]), "name": e["name"]}
             for e in entries if int(e["id"]) not in dead}
    for item in landed:
        iid = int(item["id"])
        if iid in dead:
            continue
        by_id[iid] = {"id": iid, "name": item["name"]}   # insert or refresh name
    return list(by_id.values())
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_cache.py -q`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/cache.py tests/test_cache.py
git commit -m "feat: cache load/save and upsert+prune keyed by id"
```

---

## Task 7: `llm.py` — Pydantic models + provider seam + the three calls

**Files:**
- Create: `src/rami_levy/llm.py`, `tests/test_llm.py`

**Interfaces:**
- Produces: Pydantic models (`Resolved`, `Unresolved`, `ResolveOut`, `PickOut`, `Action`, `ActionsOut`); a provider seam `LlmProvider.call(system, user_text, out_model, thinking=None) -> <out_model>`; backends `ClaudeCliProvider` (default — shells out to `claude -p --json-schema`) and `AnthropicApiProvider` (`messages.parse`); a factory `make_provider(config)`; and `resolve(list_text, cache_entries, provider)`, `pick(phrase, qty, candidates, provider)`, `actions(cart_snapshot, pending_snapshot, user_text, provider)`. No more `client`/`model` args on those three — the provider owns them.
- Consumes: a `LlmProvider` (real or `FakeProvider`).

- [ ] **Step 1: Write the failing test**

`tests/test_llm.py`:
```python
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
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_llm.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/llm.py`:
```python
import json, subprocess, tempfile
from typing import Literal
from pydantic import BaseModel, ValidationError

# --- Pydantic models (the schema enforced at every call point) ---

class Resolved(BaseModel):
    id: int
    qty: str = "1.00"

class Unresolved(BaseModel):
    phrase: str
    qty: str = "1.00"

class ResolveOut(BaseModel):
    resolved: list[Resolved]
    unresolved: list[Unresolved]

class PickOut(BaseModel):
    chosen_id: int | None = None
    confidence: float
    reason: str

class Action(BaseModel):
    type: Literal["pick", "drop", "qty", "search", "skip"]
    id: int | None = None       # pick: product id
    qty: str | None = None      # pick/qty: "1.00"
    ref: int | None = None      # drop/qty: the cart item id
    query: str | None = None    # search: a new phrase

class ActionsOut(BaseModel):
    actions: list[Action]

# --- Provider seam ---

class LlmProvider:
    def call(self, system, user_text, out_model, thinking=None):
        raise NotImplementedError

class ClaudeCliProvider(LlmProvider):
    """Default. Shells out to `claude -p --json-schema` (verified to return
    validated JSON). Runs from a temp cwd so no project CLAUDE.md leaks in.
    Auth/provider is whatever `claude` resolves to — subscription quota by
    default. `thinking` is ignored here (the CLI manages its own)."""
    def call(self, system, user_text, out_model, thinking=None):
        schema = json.dumps(out_model.model_json_schema())
        prompt = user_text
        for attempt in range(2):
            proc = subprocess.run(
                ["claude", "-p", "--output-format", "json",
                 "--system-prompt", system, "--json-schema", schema, prompt],
                capture_output=True, text=True, cwd=tempfile.mkdtemp(), timeout=180)
            if proc.returncode != 0:
                raise RuntimeError(f"claude -p failed: {proc.stderr[:200]}")
            env = json.loads(proc.stdout)
            data = env.get("structured_output")
            if data is None:
                data = json.loads(env["result"])
            try:
                return out_model.model_validate(data)
            except ValidationError as e:
                if attempt:
                    raise
                prompt = (user_text + f"\n\nPrevious output failed validation: {e}. "
                          "Output valid JSON matching the schema only.")
        raise RuntimeError("unreachable")

class AnthropicApiProvider(LlmProvider):
    def __init__(self, client, model):
        self.client, self.model = client, model
    def call(self, system, user_text, out_model, thinking=None):
        kw = dict(model=self.model, max_tokens=2048, system=system,
                  messages=[{"role": "user", "content": user_text}],
                  output_format=out_model)
        if thinking:
            kw["thinking"] = thinking
        return self.client.messages.parse(**kw).parsed_output

def make_provider(config):
    if config.get("llm_provider") == "api":
        import anthropic
        return AnthropicApiProvider(anthropic.Anthropic(), config["model"])
    return ClaudeCliProvider()

# --- The three call points ---

_RESOLVE_SYS = ("You match a free-text shopping list to a product cache. For each "
  "list item, if a cached product name is clearly the same product, put its id in "
  "`resolved` (with qty, default '1.00'). Everything else goes in `unresolved`. "
  "Return only the structured object.")

def resolve(list_text, cache_entries, provider):
    user = (f"CACHE (id, name): {json.dumps(cache_entries, ensure_ascii=False)}\n\n"
            f"SHOPPING LIST:\n{list_text}")
    return provider.call(_RESOLVE_SYS, user, ResolveOut)

_PICK_SYS = ("Pick the single product that matches the user's phrase. Choose the "
  "best `chosen_id` from the candidates and set `confidence` (0..1). If none "
  "clearly matches, set `chosen_id` null and confidence low. Return only the object.")

def pick(phrase, qty, candidates, provider):
    user = (f"PHRASE: {phrase} (qty {qty})\nCANDIDATES:\n"
            f"{json.dumps(candidates, ensure_ascii=False)}")
    return provider.call(_PICK_SYS, user, PickOut)

_ACT_SYS = ("Translate the user's free-text instruction into a list of cart "
  "actions. Types: pick (add/choose id with qty), drop (remove item by ref id), "
  "qty (change qty of ref id), search (add a new unresolved phrase), skip (drop "
  "an unresolved item by ref). If the instruction makes no changes, return an "
  "empty actions list. Return only the object.")

def actions(cart_snapshot, pending_snapshot, user_text, provider):
    user = (f"CART:\n{json.dumps(cart_snapshot, ensure_ascii=False)}\n"
            f"PENDING:\n{json.dumps(pending_snapshot, ensure_ascii=False)}\n"
            f"USER:\n{user_text}")
    return provider.call(_ACT_SYS, user, ActionsOut, thinking={"type": "adaptive"})
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_llm.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/llm.py tests/test_llm.py
git commit -m "feat: pydantic models and the three schema-constrained llm calls"
```

---

## Task 8: `resolver.py` — glue catalog + llm + cache

**Files:**
- Create: `src/rami_levy/resolver.py`, `tests/test_resolver.py`

**Interfaces:**
- Produces: `resolve_list(list_text, cache_entries, provider)` → delegates to `llm.resolve`. And `resolve_item(phrase, qty, store, http, provider, threshold=0.6) -> dict` returning `{"chosen_id": int|None, "candidates": list}` (top-3 when low confidence / no match).
- Consumes: `catalog.search`, `llm.pick`.

- [ ] **Step 1: Write the failing test**

`tests/test_resolver.py`:
```python
from rami_levy import resolver
from conftest import FakeProvider, FakeHttp, FakeResp

def test_resolve_list_delegates_to_llm():
    out = resolver.llm.ResolveOut(resolved=[], unresolved=[resolver.llm.Unresolved(phrase="x")])
    r = resolver.resolve_list("x", [], FakeProvider([out]))
    assert r.unresolved[0].phrase == "x"

def test_resolve_item_confident_returns_chosen_id():
    cands = [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}, {"id": 3, "name": "c"}]
    fake_http = FakeHttp({"/api/catalog": FakeResp(200, {"data": [
        {"id": 1, "name": "a", "price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": ["412"], "gs": {}},
        {"id": 2, "name": "b", "price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": ["412"], "gs": {}},
        {"id": 3, "name": "c", "price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": ["412"], "gs": {}}]})
    pick = resolver.llm.PickOut(chosen_id=2, confidence=0.9, reason="ok")
    r = resolver.resolve_item("phrase", "1.00", "412", fake_http, FakeProvider([pick]), threshold=0.6)
    assert r["chosen_id"] == 2 and r["candidates"] == []

def test_resolve_item_low_confidence_keeps_top3_candidates():
    cands_raw = {"data": [{"id": i, "name": f"n{i}", "price": {"price": 1}, "prop": {"by_kilo": 0},
        "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
        "available_in": ["412"], "gs": {}} for i in (1, 2, 3)]}
    fake_http = FakeHttp({"/api/catalog": FakeResp(200, cands_raw)})
    pick = resolver.llm.PickOut(chosen_id=None, confidence=0.2, reason="unsure")
    r = resolver.resolve_item("p", "1.00", "412", fake_http, FakeProvider([pick]), threshold=0.6)
    assert r["chosen_id"] is None and len(r["candidates"]) == 3
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_resolver.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/resolver.py`:
```python
from . import catalog, llm

def resolve_list(list_text, cache_entries, provider):
    return llm.resolve(list_text, cache_entries, provider)

def resolve_item(phrase, qty, store, http, provider, threshold=0.6):
    cands = catalog.search(phrase, store, http=http)
    pick = llm.pick(phrase, qty, cands, provider)
    if pick.chosen_id is not None and pick.confidence >= threshold:
        return {"chosen_id": pick.chosen_id, "candidates": []}
    return {"chosen_id": None, "candidates": cands[:3]}
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_resolver.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/resolver.py tests/test_resolver.py
git commit -m "feat: resolver glues catalog search and llm pick with threshold"
```

---

### Phase 3 — Full loop + CLI (Tasks 9–11)

**Builds:** `BypassDelivery`, the orchestrator loop (dead-id re-resolve, stall handling, empty-actions termination, cache write), and the CLI (render, prompt, open `/he/dashboard/checkout`).

**Checkpoint (gate before Phase 4):** `pytest` for T9–T11 is green **and** a live end-to-end run: `rami-levy ברוקולי` builds the cart, the loop terminates, `cache.json` is written, and `/he/dashboard/checkout` opens with the item present (the API→checkout probe we already verified, now CLI-driven). Reviewer signs off.

---

## Task 9: `delivery.py` — BypassDelivery (v1)

**Files:**
- Create: `src/rami_levy/delivery.py`, `tests/test_delivery.py`

**Interfaces:**
- Produces: `BypassDelivery(store, supply_at)` — a no-op holder; v1 relies on the account's persisted `deliveryTimesCustomer`. The interface exists so v2 can swap in `InteractiveDelivery`.

- [ ] **Step 1: Write the failing test**

`tests/test_delivery.py`:
```python
from rami_levy import delivery

def test_bypass_exposes_store_and_supply_at():
    d = delivery.BypassDelivery(store="412", supply_at="2026-07-16T00:00:00.000Z")
    assert d.store == "412" and d.supply_at.startswith("2026-07-16")
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_delivery.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/delivery.py`:
```python
from dataclasses import dataclass

@dataclass
class BypassDelivery:
    """v1: rely on the account's persisted deliveryTimesCustomer. The store and
    supply_at here are read-only echoes used to build cart bodies; no supply
    endpoints are called. v2 will add InteractiveDelivery behind the same shape."""
    store: str
    supply_at: str
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_delivery.py -q`
Expected: 1 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/delivery.py tests/test_delivery.py
git commit -m "feat: bypass delivery module for v1"
```

---

## Task 10: `agent.py` — the orchestrator loop

**Files:**
- Create: `src/rami_levy/agent.py`, `tests/test_agent.py`

**Interfaces:**
- Produces: `Agent(sess, http, provider, cache_path, config)` with `.run(list_text, input_fn=input, render=print)` → `(cart, dead_ids)`. `input_fn` and `render` are injectable for testing.
- Consumes: `cart.Cart`, `cart.clear`, `resolver.resolve_list`, `resolver.resolve_item`, `cache.load/save/upsert_and_prune`, `llm.actions`, and `Session`. `provider` is an `LlmProvider`; `config` is used only for `confidence_threshold` (the model lives inside the provider).

The loop (deterministic; LLM only at RESOLVE / PICK / ACTIONS):
```
clear(sess)
resolved, unresolved = RESOLVE(list, cache)
cart += resolved; pending = unresolved
dead |= submit_and_diff(); pending += re-resolve(dead)
loop (max_iterations guard):
  for each pending without a resolution:
      r = resolve_item(...)            # SEARCH + PICK
      if r.chosen_id: cart.add(id); else keep r.candidates
  dead |= submit_and_diff()
  render(cart, system, pending)
  actions = ACTIONS(cart, pending, input_fn())
  if actions == []:
      if no pending unresolved: break          # → cache write + handoff
      else: render stall; continue
  apply actions (pick/drop/qty/search/skip)
cache.save(upsert_and_prune(cart, dead))
```

- [ ] **Step 1: Write the failing test**

`tests/test_agent.py`:
```python
import json
from rami_levy import agent, llm
from conftest import FakeHttp, FakeResp, FakeProvider

class Sess:
    store, supply_at, headers = "412", "2026-07-16T00:00:00.000Z", {}

def _cart_resp(ids):
    return {"items": [{"id": i, "quantity": 1, "price": 1, "name": f"n{i}"} for i in ids]}

def test_run_terminates_on_empty_actions_and_writes_cache(tmp_path):
    cache_path = str(tmp_path / "c.json")
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, _cart_resp([141214, 164854]))})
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
    # cart POSTs in order: clear → iter1 submit (99999999 dropped) → iter2 submit (141214 lands)
    seq = iter([_cart_resp([164854]), _cart_resp([164854]), _cart_resp([141214, 164854])])
    fake = FakeHttp({"/api/v2/cart": lambda body: FakeResp(200, next(seq))})
    fake._routes["/api/catalog"] = FakeResp(200, {"data": [
        {"id": 141214, "name": "n141214", "price": {"price": 1}, "prop": {"by_kilo": 0},
         "department": {"name": "d"}, "group": {"name": "g"}, "subGroup": {"name": "s"},
         "available_in": ["412"], "gs": {}}]})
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
    fake = FakeHttp({"/api/v2/cart": FakeResp(200, _cart_resp([164854]))})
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
```

`_force_pending` is a test hook: when set, the loop skips RESOLVE and starts with those pending items (used to exercise the stall path without a full RESOLVE).

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_agent.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/agent.py`:
```python
from . import cart as cartmod, resolver, cache, llm

class Agent:
    def __init__(self, sess, http, provider, cache_path, config):
        self.sess, self.http, self.provider = sess, http, provider
        self.cache_path, self.config = cache_path, config
        self._force_pending = None     # test hook

    def _resolve_pending(self, pending):
        # SEARCH + PICK for any pending item without a chosen id and without candidates
        for item in pending:
            if item.get("chosen_id") is None and item.get("candidates") is None:
                r = resolver.resolve_item(item["phrase"], item.get("qty", "1.00"),
                                          self.sess.store, self.http, self.provider,
                                          self.config["confidence_threshold"])
                if r["chosen_id"] is not None:
                    item["chosen_id"] = r["chosen_id"]
                else:
                    item["candidates"] = r["candidates"]

    def run(self, list_text, input_fn=input, render=print, max_iterations=20):
        c = cartmod.Cart()
        cache_entries = cache.load(self.cache_path)
        cartmod.clear(self.sess, http=self.http)

        if self._force_pending is not None:
            pending = [dict(p) for p in self._force_pending]
        else:
            r = resolver.resolve_list(list_text, cache_entries, self.provider)
            for x in r.resolved:
                c.add(x.id, x.qty)
            pending = [{"phrase": u.phrase, "qty": u.qty} for u in r.unresolved]

        dead = set()
        for _ in range(max_iterations):
            self._resolve_pending(pending)
            for item in pending:
                if item.get("chosen_id") is not None:
                    c.add(item["chosen_id"], item.get("qty", "1.00"))
            dead |= c.submit_and_diff(self.sess, http=self.http)
            for d in list(dead):                      # drop dead ids + seed re-resolve once
                c.drop(d)
                if not any(p.get("seed_dead") == d for p in pending):
                    name = next((e["name"] for e in cache_entries if e["id"] == d), str(d))
                    pending.append({"phrase": name, "qty": "1.00", "seed_dead": d})
            user_items, system_items = c.classify(c.last_response_items)
            render(user_items, system_items, pending)
            acts = llm.actions(self._snapshot(user_items), pending,
                               input_fn(), self.provider).actions
            if not acts:
                if not any(p.get("chosen_id") is None for p in pending):
                    break                             # clean termination
                render([], [], pending)               # stall: re-prompt
                continue
            self._apply(c, pending, acts)
        else:
            render(["(max iterations reached)"], [], pending)

        landed = [{"id": u["id"], "name": u["name"]}
                  for u in c.last_response_items if str(u["id"]) in c.items]
        cache.save(self.cache_path,
                   cache.upsert_and_prune(cache_entries, landed, dead))
        return c, dead

    @staticmethod
    def _snapshot(user_items):
        return [{"id": u["id"], "name": u["name"], "qty": u["quantity"]} for u in user_items]

    def _apply(self, c, pending, acts):
        for a in acts:
            if a.type == "pick" and a.id is not None:
                c.add(a.id, a.qty or "1.00")
            elif a.type == "drop" and a.ref is not None:
                c.drop(a.ref)
            elif a.type == "qty" and a.ref is not None:
                c.set_qty(a.ref, a.qty or "1.00")
            elif a.type == "search":
                pending.append({"phrase": a.query, "qty": a.qty or "1.00"})
            elif a.type == "skip":
                pending[:] = [p for p in pending if p.get("chosen_id") != a.ref]
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_agent.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/agent.py src/rami_levy/cart.py tests/test_agent.py
git commit -m "feat: orchestrator loop with re-resolve, stall handling, termination"
```

---

## Task 11: `cli.py` — entry, render, handoff

**Files:**
- Create: `src/rami_levy/cli.py`, `tests/test_cli.py`

**Interfaces:**
- Produces: `main(argv=None)` — reads the list (arg or stdin), builds the `Session`, `Agent`, drives `run`, renders the cart + pending each loop, opens `/checkout` at the end. `render(user, system, pending)` formats a human-readable block.

- [ ] **Step 1: Write the failing test**

`tests/test_cli.py`:
```python
import builtins
from rami_levy import cli

def test_render_formats_items_and_pending(capsys):
    cli.render([{"id": 1, "name": "milk", "quantity": 2, "price": 10}],
               [{"id": 164854, "name": "מחיר משלוח", "price": 35.9}],
               [{"phrase": "eggs", "candidates": [{"id": 9, "name": "eggs"}]}])
    out = capsys.readouterr().out
    assert "milk" in out and "מחיר משלוח" in out and "eggs" in out

def test_read_list_from_arg():
    assert cli.read_list(["milk", "eggs"]) == "milk eggs"

def test_read_list_from_stdin(monkeypatch):
    monkeypatch.setattr("sys.stdin", _Stdin("bread\n"))
    assert cli.read_list([]) == "bread\n"

class _Stdin:
    def __init__(self, s): self.s = s
    def read(self): return self.s
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python3 -m pytest tests/test_cli.py -q`

- [ ] **Step 3: Implement**

`src/rami_levy/cli.py`:
```python
import sys, json, webbrowser
from . import session, agent as agentmod, llm
from .rami_http import RamiHttpError

def read_list(argv):
    rest = argv[1:]
    if rest:
        return " ".join(rest)
    return sys.stdin.read()

def render(user_items, system_items, pending):
    print("--- cart ---")
    for u in user_items:
        print(f"  {u['quantity']} x {u['name']}  ({u.get('price')}₪)")
    for s in system_items:
        print(f"  [system] {s['name']}  ({s.get('price')}₪)")
    unresolved = [p for p in pending if p.get("chosen_id") is None]
    if unresolved:
        print("--- needs your pick ---")
        for p in unresolved:
            cands = p.get("candidates") or []
            cs = ", ".join(f"{c['id']}:{c['name']}" for c in cands) or "(no candidates)"
            print(f"  {p['phrase']}  →  {cs}")
    print("(describe edits, or just press Enter when done)")

def main(argv=None):
    argv = argv if argv is not None else sys.argv
    config = json.load(open("config.json"))
    import httpx
    http = httpx.Client()
    sess = session.Session.from_env(config["session_env_path"], http=http,
                                    supply_at_offset_days=config["supply_at_offset_days"])
    provider = llm.make_provider(config)   # "cli" (claude -p, default) or "api"
    a = agentmod.Agent(sess, http, provider, config["cache_path"], config)
    a.run(read_list(argv))
    webbrowser.open("https://www.rami-levy.co.il/he/dashboard/checkout")
    print("Opened checkout — finalize delivery + payment in the browser.")

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run — expect PASS**

Run: `python3 -m pytest tests/test_cli.py -q`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/rami_levy/cli.py tests/test_cli.py
git commit -m "feat: cli entry point, render, and checkout handoff"
```

---

### Phase 4 — Harden (Task 12)

**Builds:** README runbook + gated live smoke test.

**Checkpoint (final):** README is accurate (setup, run, switch provider), `pytest -m live` passes, and a second end-to-end run that includes an edit ("drop the broccoli") exercises the ACTIONS loop. Done.

---

## Task 12: README runbook + live smoke test

**Files:**
- Create: `README.md`, `tests/test_smoke_live.py` (marked `@pytest.mark.live`, skipped by default)

**Interfaces:**
- Produces: a runbook a fresh user can follow (install, capture session, run), and a live end-to-end test gated behind a marker.

- [ ] **Step 1: Write the README**

`README.md`:
```markdown
# Rami Levy Order Agent

Turns a free-text shopping list into a Rami Levy cart via the site's APIs, then
hands off to /checkout. Never pays. See `docs/2026-07-13-design.md`.

## Setup
1. `python3 -m pip install -e .`
2. LLM provider: default is `claude -p` (uses your Claude subscription quota —
   no API key needed). To use the Anthropic API instead, set `config.json`
   `"llm_provider": "api"` and `export ANTHROPIC_API_KEY=...` (or `ant auth login`).
3. Log into rami-levy.co.il in Chrome, add any item to the cart, then in
   DevTools → Network find the `POST /api/v2/cart` request, right-click →
   Copy → Copy as cURL. Save it to `probes/.cart_curl.txt` and run
   `./probes/extract_session.sh` (writes gitignored `probes/.session.env`).
   Refresh ~every 60 days.

## Run
`rami-levy milk 3, eggs, bread`        # or pipe a list via stdin

You'll see the cart built; describe edits in free text, or press Enter when done.
The tool opens the checkout page (`/he/dashboard/checkout`) for you to confirm
delivery slot and pay.

## Tests
`python3 -m pytest -q`                 # unit (no network)
`python3 -m pytest -m live -q`         # live smoke (needs probes/.session.env)
```

- [ ] **Step 2: Write the live smoke test**

`tests/test_smoke_live.py`:
```python
import os, json, httpx, pytest
pytestmark = pytest.mark.live

def test_session_and_cart_roundtrip():
    from rami_levy import session, cart
    http = httpx.Client()
    sess = session.Session.from_env("probes/.session.env", http=http)
    assert sess.store == "412"
    cart.clear(sess, http=http)          # starts clean
    c = cart.Cart(); c.add("141214", "1.00")
    dead = c.submit_and_diff(sess, http=http)
    assert dead == set()                 # 141214 is valid at 412
    cart.clear(sess, http=http)
```

Register the marker in `pyproject.toml` under `[tool.pytest.ini_options]`:
```toml
markers = ["live: hits the real Rami Levy API (needs probes/.session.env)"]
addopts = "-m 'not live'"
```

- [ ] **Step 3: Run unit suite (live excluded) + commit**

Run: `python3 -m pytest -q`
Expected: all unit tests pass, smoke skipped.

```bash
git add README.md tests/test_smoke_live.py pyproject.toml
git commit -m "feat: readme runbook and gated live smoke test"
```

- [ ] **Step 4 (manual, with the user's live session): run the smoke test**

Run: `python3 -m pytest -m live -q`
Expected: 1 passed (session loads, store=412, cart clear/add/clear works).

- [ ] **Step 5: First end-to-end manual run**

Run: `rami-levy ברוקולי, חלב` (or via stdin). Confirm the cart builds, edits work, and `/checkout` opens. Fix any issues; commit fixes.

---

## Self-Review (run before handing off)

1. **Spec coverage:** catalog ✓ (T4), cart contract ✓ (T5), auth/session ✓ (T3), cache ✓ (T6), orchestrator ✓ (T10), llm provider + `claude -p` default ✓ (T7), delivery bypass ✓ (T9), resolver ✓ (T8), cli/handoff ✓ (T11), clear-by-default ✓ (T10), dead-id diff ✓ (T5), store-from-customer ✓ (T3). Runbook ✓ (T12).
2. **Placeholder scan:** none — every step has code or an exact command.
3. **Type consistency:** the seam is `LlmProvider.call(system, user_text, out_model, thinking=None)`. `submit_and_diff` returns `set[str]` and populates `cart.last_response_items`; `classify(response_items)` returns `(user, system)`; `resolve_item` returns `{"chosen_id","candidates"}`; `Action.ref` is `int|None`. `Agent(sess, http, provider, cache_path, config)` — no `client`/`model` args (the model lives inside the provider); `make_provider(config)` picks `ClaudeCliProvider` (default) or `AnthropicApiProvider`.
