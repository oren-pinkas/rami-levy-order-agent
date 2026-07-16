---
name: rami-levy-shop
description: Build a Rami Levy grocery cart from a free-text shopping list via API tools, then open checkout. Use when the user wants to shop at Rami Levy, fill a cart, or order groceries through the agent-native tools (never pays).
---

# Rami Levy Shop (agent-native)

Drive shopping from this session. You reason (resolve list → pick products → edit cart). Python tools only talk to Rami Levy APIs and print JSON. **Never pay** — there is no pay tool; hand off at checkout.

Repo: `~/Oren/lab/rami-levy-order-agent`

Run tools with:

```bash
cd ~/Oren/lab/rami-levy-order-agent
PYTHONPATH=src python3 -m rami_levy.tools <cmd> ...
```

(Or `pip install -e .` once, then `python3 -m rami_levy.tools …`.)

All commands print JSON on stdout. Read that; do not invent product ids.

## Session gate (before anything else)

Check `probes/.session.env` in the repo (mtime / age). **Do not** call `session` until this passes — or the user has refreshed and confirmed.

### Missing file

Stop. Tell the user this is a **one-time setup** that lasts **~60 days**, then walk them through:

1. Log into [rami-levy.co.il](https://www.rami-levy.co.il) in the browser.
2. Add any item to the cart (triggers a cart POST).
3. DevTools → Network → find `POST /api/v2/cart` → right-click → **Copy as cURL**.
4. Save the cURL into `probes/.cart_curl.txt` (repo root relative).
5. Run `./probes/extract_session.sh` — writes gitignored `probes/.session.env`.

Wait until they say it's done, then continue.

### File exists but older than 60 days

Warn: the session **might be expired**. Ask them to refresh with the **same steps** above (overwrite `.cart_curl.txt`, re-run `extract_session.sh`). Proceed only after they confirm (or explicitly say to try anyway).

### File exists and age ≤ 60 days

Continue to the loop.

## Before cart building — warn the user

**Before** the first `cart-clear` / `cart-add` / any cart mutation, warn the user and wait for acknowledgment.

The agent API can clear the **server** cart, but the site also keeps cart state in the browser (`localStorage`). If that is dirty, opening checkout can merge old leftovers back onto the server. Do **not** try to automate emptying the browser cart — ask the user to do it.

Required warning (adapt wording, keep the steps):

> In the Chrome profile where you are logged into Rami Levy:
> 1. Open https://www.rami-levy.co.il/he/online/market
> 2. Empty the cart: click **רוקן סל**, then confirm **כן, מחיקת הסל**
> 3. Close all Rami Levy tabs. Leave them closed until I open checkout.
>
> Next I will rebuild the cart via API from this list. If you skip the UI empty, old items can reappear at checkout.

Do not start building the cart until they confirm they emptied the cart in their authenticated browser **and** closed the tabs. Only open the browser at handoff via `open-checkout`.

## Commands

| Cmd | Purpose |
|-----|---------|
| `session` | Load auth, resolve `store`, reset local cart mirror. Caches store in `.rami-levy-state.json`. |
| `cache-load [--path PATH]` | Preference cache `{id,name}[]`. Creates empty `./cache.json` if missing. Optional `--path`. |
| `search <q> [--limit N]` | Live catalog. Projected fields only. Default `--limit 10`. Needs prior `session`. |
| `cart-add <id> [qty]` | Add/update in local mirror, POST full cart, report `dead_ids`. |
| `cart-drop <id>` | Drop from mirror, POST, report dead. |
| `cart-show` | Local mirror + last user/system lines. |
| `cart-clear` | DELETE `www-api.../site/cart/delete` (needs `RL_AUTH` Bearer), then POST `items:{}` and emit `remaining` from that response. |
| `cache-save [--path PATH]` | Upsert landed user items into preference cache; prune dead ids. |
| `open-checkout` | Open `/he/dashboard/checkout` in browser. |

Optional: `session --env PATH --cache PATH`, `search --store ID` (override).

## Loop

1. **Session gate** (above) — then `session` (resets local cart mirror only; does **not** clear remote).
2. **Browser empty + close warning** (above) — wait for user ack (UI empty cart done, tabs closed) before any cart mutation.
3. **Always** `cart-clear` — empty remote cart + local mirror (belt-and-suspenders after the user’s UI clear). Do not skip.
4. `cache-load` — match list phrases against `entries` by name when confident.
5. For each unmatched phrase: `search <phrase>` → pick best `id` from `results` (you pick; no subprocess LLM).
6. `cart-add <id> [qty]` for each pick. If `dead_ids` non-empty, re-search and try another id.
7. Show the user the cart (`cart-show`); apply edits via add/drop.
8. When user is happy: `cache-save`, then `open-checkout`. Stop. User finalizes delivery + payment in the browser.

## Safety

- No payment / place-order tool exists. Do not invent one.
- Cart API is replace-semantics; the tools own the mirror — never forge a full cart map yourself.
- System lines (e.g. delivery fee "מחיר משלוח") appear in `system`; never `cart-add` those ids.
- Quantity strings are like `"1.00"` (site convention). By-kilo produce uses decimals (`"1.50"`).

## Preference cache vs search

- **cache** = previously bought `{id,name}` — prefer when the name clearly matches.
- **search** = live `POST /api/catalog` — use on misses or when cache id comes back dead.
