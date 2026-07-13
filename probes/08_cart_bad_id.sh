#!/usr/bin/env bash
# How does /api/v2/cart handle a bad/discontinued id? Three outcomes matter:
#   (a) whole POST rejects (4xx/5xx) -> we must validate ids before posting
#   (b) 200 but the bad id is absent from response items -> detect by diff
#   (c) 200 with a per-item error field -> read that field
# Mixes a known-good id (141214) with a bogus one (99999999) so we can tell
# whether a bad id poisons the good one. Ends by clearing the cart.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
URL='https://www.rami-levy.co.il/api/v2/cart'

post() {
  local items="$1" label="$2"
  local body
  body=$(python3 -c 'import json,sys; print(json.dumps({"store":"331","isClub":0,"supplyAt":"2026-07-16T00:00:00.000Z","items":json.loads(sys.argv[1]),"meta":None}))' "$items")
  local code
  code=$(/usr/bin/curl -sS --max-time 30 -o /tmp/rl_b.json -w '%{http_code}' -X POST "$URL" \
    -H "ecomtoken: $RL_ECOMTOKEN" -H 'accept: application/json, text/plain, */*' \
    -H 'content-type: application/json;charset=UTF-8' -H 'locale: he' \
    -H 'origin: https://www.rami-levy.co.il' -H 'referer: https://www.rami-levy.co.il/' \
    -H "user-agent: $UA" -b "$RL_COOKIE" --data "$body" || echo ERR)
  echo "  --- $label : POST $items -> HTTP $code ---"
  python3 - <<'PY'
import json
raw = open("/tmp/rl_b.json", encoding="utf-8", errors="replace").read()
try:
    d = json.loads(raw)
except Exception:
    print("    body not JSON (len=%d): %r" % (len(raw), raw[:200])); raise SystemExit
its = d.get("items") or []
ids = [i.get("id") for i in its]
# surface anything error-shaped anywhere in the top level
errish = {k: v for k, v in d.items() if k and any(s in k.lower() for s in ("err","message","invalid","warning","fail"))}
print("    top-level keys:", list(d.keys()))
print("    items ids:", ids)
if errish: print("    error-ish fields:", errish)
PY
  sleep 1
}

echo "=== bad / discontinued id handling ==="
post '{}'                                  "0 clear"
post '{"141214":"1.00","99999999":"1.00"}' "1 valid + bogus"
post '{"99999999":"1.00"}'                 "2 bogus only"
post '{}'                                  "Z clear"
echo "=== done (cart cleared) ==="
