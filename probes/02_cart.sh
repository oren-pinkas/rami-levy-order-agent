#!/usr/bin/env bash
# Read-only cart probe. Sources .session.env (extracted from .cart_curl.txt)
# and hits GET /api/v2/cart to confirm:
#   - the auth bundle (bearer + ecomtoken + cookie) actually authenticates, and
#   - Cloudflare's cf_clearance is accepted by plain curl from this machine
#     (if not, we must route cart calls through a browser context).
# Does NOT mutate the cart. Prints status + shape only.
#
# Usage: ./02_cart.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'

code=$(/usr/bin/curl -sS -o /tmp/rl_cart.json -w '%{http_code} %{content_type}' \
  -X GET "$URL" \
  -H "authorization: Bearer $RL_AUTH" \
  -H "ecomtoken: $RL_ECOMTOKEN" \
  -H 'accept: application/json, text/plain, */*' \
  -H 'content-type: application/json;charset=UTF-8' \
  -H 'locale: he' \
  -H 'origin: https://www.rami-levy.co.il' \
  -H 'referer: https://www.rami-levy.co.il/he/online/search' \
  -H "user-agent: $UA" \
  -b "$RL_COOKIE")
echo "GET /api/v2/cart -> $code"

python3 -c '
import json
raw = open("/tmp/rl_cart.json", encoding="utf-8", errors="replace").read()
try:
    d = json.loads(raw)
    print("top-level keys:", list(d.keys())[:25])
    items = d.get("items") if isinstance(d, dict) else None
    if isinstance(items, list):
        print("items: list, len=", len(items))
        if items: print("sample item keys:", list(items[0].keys())[:25])
    elif isinstance(items, dict):
        print("items: dict, len=", len(items), "sample:", dict(list(items.items())[:3]))
    elif items is None and isinstance(d, dict):
        # maybe nested under data
        print("(no top-level items key)")
except Exception as e:
    print("not JSON:", e)
    print(raw[:300])
'
