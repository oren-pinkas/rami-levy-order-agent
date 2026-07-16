# Rami Levy Order Agent

Your agent shops at Rami Levy — you pay.

## Setup

```bash
python3 -m pip install -e .
./scripts/install-skill.sh   # Claude Code + Cursor
```

**LLM provider** — `config.json: "llm_provider"`:
- `"cursor"` (default) — uses `cursor-agent` on your Cursor login.
- `"cli"` — uses `claude -p` (needs an active Claude subscription).
- `"api"` — Anthropic API; set `export ANTHROPIC_API_KEY=...`.

Session auth (`probes/.session.env`) is handled by the skill on first use — one-time capture, lasts ~60 days.

## Use

Ask your agent to shop, e.g.:

> Shop at Rami Levy: חלב, ביצים, ענבים

It builds the cart via API tools, shows you the picks, then opens checkout. You finalize delivery and payment in the browser. Confirmed picks land in `cache.json` for next time.

## Tests

```
python3 -m pytest -q          # unit tests (no network)
python3 -m pytest -m live -q  # live smoke (needs probes/.session.env; mutates + clears your cart)
```
