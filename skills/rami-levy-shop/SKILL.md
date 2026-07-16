---
name: rami-levy-shop
description: Build a Rami Levy grocery cart from a free-text shopping list via API tools, then open checkout. Use when the user wants to shop at Rami Levy, fill a cart, or order groceries through the agent-native tools (never pays).
---

# Rami Levy Shop (agent-native)

Drive shopping from this session. You reason (resolve list → pick products → edit cart). Python tools only talk to Rami Levy APIs and print JSON. **Never pay** — there is no pay tool; hand off at checkout.

## Setup (once per working directory)

Repo: `~/Oren/lab/rami-levy-order-agent`

```bash
cd ~/Oren/lab/rami-levy-order-agent
# needs probes/.session.env (auth); refresh via probes/extract_session.sh if stale
```

Run tools with:

```bash
cd ~/Oren/lab/rami-levy-order-agent
PYTHONPATH=src python3 -m rami_levy.tools <cmd> ...
```

(Or `pip install -e .` once, then `python3 -m rami_levy.tools …`.)

All commands print JSON on stdout. Read that; do not invent product ids.

## Commands

| Cmd | Purpose |
|-----|---------|
| `session` | Load auth, resolve `store`, reset local cart mirror. Caches store in `.rami-levy-state.json`. |
| `cache-load [--path PATH]` | Preference cache `{id,name}[]`. Creates empty `./cache.json` if missing. Optional `--path`. |
| `search <q> [--limit N]` | Live catalog. Projected fields only. Default `--limit 10`. Needs prior `session`. |
| `cart-add <id> [qty]` | Add/update in local mirror, POST full cart, report `dead_ids`. |
| `cart-drop <id>` | Drop from mirror, POST, report dead. |
| `cart-show` | Local mirror + last user/system lines. |
| `cart-clear` | Empty remote cart + local mirror. |
| `cache-save [--path PATH]` | Upsert landed user items into preference cache; prune dead ids. |
| `open-checkout` | Open `/he/dashboard/checkout` in browser. |

Optional: `session --env PATH --cache PATH`, `search --store ID` (override).

## Loop

1. `session` — must be first (resets cart mirror).
2. `cache-load` — match list phrases against `entries` by name when confident.
3. For each unmatched phrase: `search <phrase>` → pick best `id` from `results` (you pick; no subprocess LLM).
4. `cart-add <id> [qty]` for each pick. If `dead_ids` non-empty, re-search and try another id.
5. Show the user the cart (`cart-show`); apply edits via add/drop.
6. When user is happy: `cache-save`, then `open-checkout`. Stop. User finalizes delivery + payment in the browser.

## Safety

- No payment / place-order tool exists. Do not invent one.
- Cart API is replace-semantics; the tools own the mirror — never forge a full cart map yourself.
- System lines (e.g. delivery fee "מחיר משלוח") appear in `system`; never `cart-add` those ids.
- Quantity strings are like `"1.00"` (site convention).

## Preference cache vs search

- **cache** = previously bought `{id,name}` — prefer when the name clearly matches.
- **search** = live `POST /api/catalog` — use on misses or when cache id comes back dead.
