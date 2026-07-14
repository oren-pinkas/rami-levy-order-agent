# Rami Levy Order Agent

CLI tool: a free-text shopping list → a populated Rami Levy cart via the site's
APIs → hands off to `/he/dashboard/checkout`. Never touches payment. The LLM is
used only to parse the list, pick products from real search results, and turn
free-text edits into structured actions. See `docs/2026-07-13-design.md` for the
full design.

## Setup

1. `python3 -m pip install -e .`
2. **LLM provider** — `config.json: "llm_provider"`:
   - `"cursor"` (default) — uses `cursor-agent` on your Cursor login.
   - `"cli"` — uses `claude -p` (needs an active Claude subscription).
   - `"api"` — Anthropic API; set `export ANTHROPIC_API_KEY=...`.
3. **Capture the Rami Levy session** — log into rami-levy.co.il in Chrome, add
   any item to the cart, then in DevTools → Network find the `POST /api/v2/cart`
   request, right-click → Copy → Copy as cURL. Save it to `probes/.cart_curl.txt`
   and run `./probes/extract_session.sh` (writes gitignored `probes/.session.env`
   — ecomtoken + cookie). Refresh ~every 60 days.

## Run

```
rami-levy ברוקולי, חלב, ביצים        # list as args
echo "ברוקולי\nחלב" | rami-levy       # or via stdin
```

The cart builds and is shown; describe edits in free text ("drop the broccoli",
"change milk to 3", "add cabbage"), or press Enter when you're done. The tool
opens `/he/dashboard/checkout` for you to confirm the delivery slot and pay.
Confirmed product choices are saved to `cache.json`, so future runs resolve them
without searching.

## Tests

```
python3 -m pytest -q          # unit tests (no network)
python3 -m pytest -m live -q  # live smoke (needs probes/.session.env; mutates + clears your cart)
```
