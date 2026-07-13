#!/usr/bin/env bash
# Is the POSTed `store` honored, or does the server always use the persisted
# deliveryTimesCustomer.store_id (412) regardless? POST the same item under
# store=412, store=331 (the capture's value), and store=999 (bogus); diff the
# fee (id 164854 price), whether the item lands, and HTTP status. Ends cleared.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'
FEE_ID='164854'

post() {
  local store="$1" items="$2" label="$3"
  local body
  body=$(python3 -c 'import json,sys; print(json.dumps({"store":sys.argv[1],"isClub":0,"supplyAt":"2026-07-16T00:00:00.000Z","items":json.loads(sys.argv[2]),"meta":None}))' "$store" "$items")
  local code
  code=$(/usr/bin/curl -sS --max-time 30 -o /tmp/rl_st.json -w '%{http_code}' -X POST "$URL" \
    -H "ecomtoken: $RL_ECOMTOKEN" -H 'accept: application/json, text/plain, */*' \
    -H 'content-type: application/json;charset=UTF-8' -H 'locale: he' \
    -H 'origin: https://www.rami-levy.co.il' -H 'referer: https://www.rami-levy.co.il/' \
    -H "user-agent: $UA" -b "$RL_COOKIE" --data "$body" || echo ERR)
  python3 - "$FEE_ID" "$store" "$code" "$label" <<'PY'
import json, sys
fee_id, store, code, label = sys.argv[1:5]
try:
    d = json.load(open("/tmp/rl_st.json", encoding="utf-8", errors="replace"))
except Exception:
    print("  %-13s store=%-4s -> HTTP %s  (non-JSON)" % (label, store, code)); sys.exit()
its = d.get("items") or []
item_present = any(str(i.get("id")) == "141214" for i in its)
fee = next((i.get("price") for i in its if str(i.get("id")) == fee_id), None)
print("  %-13s store=%-4s -> HTTP %s | item landed=%s | fee(164854)=%s | subtotal=%s" % (
    label, store, code, item_present, fee, d.get("price")))
PY
  sleep 1
}

echo "=== does POSTed store matter? (item 141214 x1, same supplyAt) ==="
post 412 '{"141214":"1.00"}' "account store"
post 331 '{"141214":"1.00"}' "capture store"
post 999 '{"141214":"1.00"}' "bogus store"
post 412 '{}'                "clear"
echo "=== if the fee is identical across 412/331/999, the POSTed store is ignored ==="
