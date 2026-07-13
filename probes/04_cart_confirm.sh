#!/usr/bin/env bash
# Confirm replace semantics from a clean state AND capture the identity of every
# auto-injected system line (delivery fee, etc.) so we know what to label/filter.
# Classification uses ELIMINATION: any response item whose id is NOT in the set
# we just POSTed is tagged SYSTEM (injected by the server).
# Ends by clearing the cart.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'

post_items() {
  local items="$1" label="$2"
  local body posted_ids
  body=$(python3 -c 'import json,sys; print(json.dumps({"store":"331","isClub":0,"supplyAt":"2026-07-15T00:00:00.000Z","items":json.loads(sys.argv[1]),"meta":None}))' "$items")
  posted_ids=$(python3 -c 'import json,sys; print(",".join(json.loads(sys.argv[1]).keys()))' "$items")
  local code
  code=$(/usr/bin/curl -sS -o /tmp/rl_c.json -w '%{http_code}' -X POST "$URL" \
    -H "ecomtoken: $RL_ECOMTOKEN" \
    -H 'accept: application/json, text/plain, */*' \
    -H 'content-type: application/json;charset=UTF-8' \
    -H 'locale: he' -H 'origin: https://www.rami-levy.co.il' \
    -H 'referer: https://www.rami-levy.co.il/he/online/search' \
    -H "user-agent: $UA" -b "$RL_COOKIE" --data "$body")
  echo "  --- $label : POST $items -> $code ---"
  python3 - "$posted_ids" <<'PY'
import json, sys
posted = set(x for x in sys.argv[1].split(",") if x)
d = json.load(open("/tmp/rl_c.json"))
its = d.get("items") or []
print("    top-level totals: price=%s discount=%s quantity=%s" % (
    d.get("price"), d.get("discount"), d.get("quantity")))
for it in its:
    iid = str(it.get("id"))
    tag = "USER  " if iid in posted else "SYSTEM"
    dept = (it.get("department") or {}).get("name") if isinstance(it.get("department"), dict) else it.get("department")
    print("    [%s] id=%-8s qty=%-3s price=%-6s dept=%-22s name=%s" % (
        tag, iid, it.get("quantity"), it.get("price"), dept, it.get("name")))
PY
  sleep 1
}

echo "=== confirm replace + capture system lines (elimination) ==="
post_items '{}'                              "1 clear"
post_items '{"141214":"1.00"}'               "2 add A=141214 (real)"
post_items '{"456":"1.00"}'                  "3 add B=456     (141214 should DROP if replace)"
post_items '{}'                              "4 clear"
echo "=== done (cart cleared) ==="
