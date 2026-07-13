#!/usr/bin/env bash
# Read-only: fetch the user's configured delivery addresses via the customer
# clubs endpoint. Confirms (a) we can read addresses for the v2 delivery module,
# and (b) the account has a primed address. Prints structure only, masks street.
# Note the host is www-api.rami-levy.co.il (not www.).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
CUST_ID=919291
URL="https://www-api.rami-levy.co.il/api/v2/site/clubs/customer/${CUST_ID}"

code=$(/usr/bin/curl -sS -o /tmp/rl_addr.json -w '%{http_code} %{content_type}' \
  -X GET "$URL" \
  -H "ecomtoken: $RL_ECOMTOKEN" -H 'accept: application/json, text/plain, */*' \
  -H 'locale: he' -H 'origin: https://www.rami-levy.co.il' \
  -H 'referer: https://www.rami-levy.co.il/' -H "user-agent: $UA" -b "$RL_COOKIE")
echo "GET $URL -> $code"

python3 -c '
import json
raw=open("/tmp/rl_addr.json",encoding="utf-8",errors="replace").read()
try:
    d=json.loads(raw)
except Exception as e:
    print("not JSON:", e, "| head:", raw[:200]); raise SystemExit

def show(addr):
    if not isinstance(addr, dict): return repr(addr)[:80]
    city   = addr.get("city") or addr.get("cityName") or addr.get("city_name")
    street = addr.get("street") or addr.get("streetName") or addr.get("address")
    club   = addr.get("clubId") or addr.get("club_id") or addr.get("store") or addr.get("id")
    if street and isinstance(street,str) and len(street)>8: street = street[:6]+"..."
    return "club/store=%s city=%s street=%s" % (club, city, street)

if isinstance(d, list):
    print("root list, len=%d" % len(d))
    for a in d[:5]: print("  -", show(a))
elif isinstance(d, dict):
    print("root dict keys:", list(d.keys())[:25])
    found = False
    for k,v in d.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            found = True
            print("  list at %r: len=%d, sample keys=%s" % (k, len(v), list(v[0].keys())[:25]))
            for a in v[:5]: print("    -", show(a))
    if not found:
        print("  (no nested address list found; dumping shallow)")
        for k,v in list(d.items())[:12]: print("   ", k, "=", repr(v)[:70])
'
