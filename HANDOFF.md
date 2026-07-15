# HANDOFF — Rami Levy Order Agent (2026-07-15)

Read this first when picking up the project. (Also see the auto-injected project
memory `project_rami_levy_agent.md`.)

## Status: v1 DONE, merged to `main`

- **Repo:** `~/Oren/lab/rami-levy-order-agent`, branch `main` (only branch). v1 is
  feature-complete and live-verified; 36 unit tests + 1 gated live smoke test
  green.
- **What v1 is:** a CLI that turns a free-text shopping list into a Rami Levy
  cart via the site's APIs, then hands off to `/he/dashboard/checkout` (never
  pays). Deterministic Python orchestrator; LLM is a callee at 3 schema-
  constrained points (RESOLVE / PICK / ACTIONS).
- **Source docs:** `docs/2026-07-13-design.md` (design, the source of truth),
  `docs/2026-07-14-implementation-plan.md` (phased build plan, all phases done).

## Run / test

```
cd ~/Oren/lab/rami-levy-order-agent
python3 -m pytest -q                 # 36 unit tests (live smoke deselected)
python3 -m pytest -m live -q         # live smoke (needs probes/.session.env; clears cart)
python3 -m rami_levy.cli "חלב"       # the CLI (~45s/call via cursor; press Enter to finish)
python3 scripts/phase3_live_check.py # full loop → opens checkout (leaves item; clear after)
```

## LLM provider (important)

`config.json: "llm_provider"`:
- `"cursor"` (**default**) — `cursor-agent -p --mode ask` on the Cursor login.
  Used because **Oren's Claude subscription hit its monthly spend limit** (429).
- `"cli"` — `claude -p` (switch back when the Claude sub renews).
- `"api"` — Anthropic API (`ANTHROPIC_API_KEY`).

`cursor-agent` has no `--json-schema`, so `CursorCliProvider` prompts for the
schema and Pydantic-validates (one retry). Slow (~45s/call).

## Session / auth

- Auth bundle in gitignored `probes/.session.env` (ecomtoken + cookie). Refresh
  ~every 60 days: log into rami-levy.co.il, copy the `POST /api/v2/cart` cURL to
  `probes/.cart_curl.txt`, run `./probes/extract_session.sh`.
- uid 919291, store **412** (read from `deliveryTimesCustomer.store_id` at
  runtime — never hardcode).

## Verified API gotchas (do not re-derive — see design doc § Verified API contracts)

- Cart `POST /api/v2/cart`, auth = ecomtoken header + cookie (**no bearer needed**).
- **Replace semantics**: items map = full desired cart. Dead/wrong-store ids are
  **silently dropped** (HTTP 200, no error) — detect by diff(sent vs returned).
- Delivery fee (id 164854, "מחיר משלוח") auto-injected — recognize by
  elimination (response id ∉ posted set = system line; never re-post/cache).
- `supplyAt` required (omit → 504) but not slot-validated; send near-future
  placeholder, user picks the real slot at checkout.
- POSTed `store` gates item availability (not the fee); must equal
  `deliveryTimesCustomer.store_id` for both catalog filter and cart POST.
- Catalog is `POST /api/catalog` (anonymous; not /api/v2/, not GET). Customer
  state `GET /api/v2/site/clubs/customer/{uid}` is on `www-api.` subdomain.
- httpx passes Cloudflare from this machine (verified).

## ⏭️ Open thread — agent-native mode (next thing to discuss/build)

Oren wants to drive v1 **from inside an agent session** (claude code / cursor)
instead of the standalone CLI + subprocess LLM: the session's own model runs the
loop, Rami Levy ops become **tool subcommands**, the loop is a **skill**. The 3
LLM call points become the model's native reasoning (no subprocess, no schema).

Agreed shape (not yet built):
- `python3 -m rami_levy.tools <cmd>` over the existing modules, printing JSON:
  `session`, `search <q>`, `cache-load`, `cache-save`, `open-checkout`, cart ops.
- `skills/rami-levy-shop/SKILL.md` describing the loop.

**Two decisions still open when resuming:**
1. **Cart tool granularity** — recommended **(b) high-level**: `cart-add
   <id> <qty>` / `cart-drop <id>` / `cart-show` (tool keeps a local mirror,
   posts the full map itself, reports dead ids) — hides replace semantics from
   the agent, less rope than low-level `cart-set <full map>`.
2. **Session reload** — cache `store` to a state file after the first `session`
   call (one less GET per step), vs re-fetch each call.
3. **Skill location** — repo (`skills/…`, travels with code) vs Oren's global
   skills dir (any session can invoke).

Safety carries over: no pay tool exists; cart-then-handoff enforced by tool
surface + skill. The v1 CLI stays as the deterministic/headless option; this is
a complementary agent-native mode.

## Conventions

Python ≥ 3.11. TDD. Conventional commits `fix|feat|perf: …` (no scope). Never
commit secrets (`probes/.session.env` is gitignored). See `AGENTS.md`.
