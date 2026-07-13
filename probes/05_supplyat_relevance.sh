#!/usr/bin/env bash
# Does the server validate supplyAt at cart-build? If a past date still returns
# 200 with the item accepted, v1 can send a placeholder near-future date and let
# the user pick the real slot at /checkout. Confirms supplyAt is required (T2).
# Robust to non-JSON error bodies; always clears the cart at start and end.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'
FEE_ID='164854'

post() {
  local body="$1" label="$2"
  local code
  code=$(/usr/bin/curl -sS --max-time 30 -o /tmp/rl_s.json -w '%{http_code}' -X POST "$URL" \
    -H "ecomtoken: $RL_ECOMTOKEN" -H 'accept: application/json, text/plain, */*' \
    -H 'content-type: application/json;charset=UTF-8' -H 'locale: he' \
    -H 'origin: https://www.rami-levy.co.il' -H 'referer: https://www.rami-levy.co.il/' \
    -H "user-agent: $UA" -b "$RL_COOKIE" --data "$body" || echo "ERR")
  echo "  --- $label -> HTTP $code ---"
  python3 - "$FEE_ID" <<'PY'
import json, sys
fee_id = sys.argv[1]
raw = open("/tmp/rl_s.json", encoding="utf-8", errors="replace").read()
try:
    d = json.loads(raw)
except Exception:
    print("    body not JSON (len=%d): %r" % (len(raw), raw[:80])); sys.exit(0)
its = d.get("items") or []
fee = any(str(i.get("id")) == fee_id for i in its)
real = [i.get("id") for i in its if str(i.get("id")) != fee_id]
err = d.get("error") or d.get("message") or d.get("errors")
print("    json.status=%s real_items=%s fee_injected=%s err=%s" % (d.get("status"), real, fee, err))
PY
  sleep 1
}

echo "=== supplyAt validation at cart-build ==="
post '{"store":"331","isClub":0,"supplyAt":"2026-07-16T00:00:00.000Z","items":{},"meta":null}'                                                     "0 clear (cleanup)"
post '{"store":"331","isClub":0,"supplyAt":"2026-07-16T00:00:00.000Z","items":{"141214":"1.00"},"meta":null}'  "T1 near-future date"
post '{"store":"331","isClub":0,"items":{"141214":"1.00"},"meta":null}'                                       "T2 supplyAt OMITTED"
post '{"store":"331","isClub":0,"supplyAt":"2020-01-01T00:00:00.000Z","items":{"141214":"1.00"},"meta":null}'  "T3 PAST date"
post '{"store":"331","isClub":0,"supplyAt":"2026-07-16T00:00:00.000Z","items":{},"meta":null}'                                                     "Z clear"
echo "=== done (cart cleared) ==="
