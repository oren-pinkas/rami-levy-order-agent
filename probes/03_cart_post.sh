#!/usr/bin/env bash
# Cart auth+shape probe. Replays the exact captured body (same two items, same
# qty) so it is a net no-op on the cart. Uses ecomtoken + cookie ONLY (no
# authorization header) to learn whether ecomtoken alone authenticates.
# Prints status + the cart-state shape from the response.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'
BODY='{"store":"331","isClub":0,"supplyAt":"2026-07-15T00:00:00.000Z","items":{"141214":"1.00","164854":"1.00"},"meta":null}'

code=$(/usr/bin/curl -sS -o /tmp/rl_cart.json -w '%{http_code} %{content_type}' \
  -X POST "$URL" \
  -H "ecomtoken: $RL_ECOMTOKEN" \
  -H 'accept: application/json, text/plain, */*' \
  -H 'content-type: application/json;charset=UTF-8' \
  -H 'locale: he' \
  -H 'origin: https://www.rami-levy.co.il' \
  -H 'referer: https://www.rami-levy.co.il/he/online/search' \
  -H "user-agent: $UA" \
  -b "$RL_COOKIE" \
  --data "$BODY")
echo "POST /api/v2/cart (ecomtoken only, no bearer) -> $code"

python3 -c '
import json
raw = open("/tmp/rl_cart.json", encoding="utf-8", errors="replace").read()
try:
    d = json.loads(raw)
except Exception as e:
    print("not JSON:", e); print(raw[:300]); raise SystemExit

def find_items(obj, path=""):
    # hunt for the cart line-items array/dict anywhere in the response
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in ("items", "cart", "products", "lines") and isinstance(v, (list, dict)):
                hits.append((path+"/"+k, v))
            hits += find_items(v, path+"/"+k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            hits += find_items(v, path+f"[{i}]")
    return hits

print("top-level keys:", list(d.keys())[:25] if isinstance(d, dict) else f"<{type(d).__name__}>")
for p, v in find_items(d)[:4]:
    if isinstance(v, list):
        print(f"{p}: list len={len(v)}")
        if v: print("  sample:", {kk: v[0].get(kk) for kk in ("id","name","qty","quantity","price","product_id") if isinstance(v[0], dict) and kk in v[0]} or v[0])
    else:
        print(f"{p}: dict {dict(list(v.items())[:5])}")
'
