#!/usr/bin/env bash
# Inspect the persisted delivery state on the account: dump the `user` and
# `deliveryTimesCustomer` sections of clubs/customer/{id} (PII masked) to locate
# the saved address + delivery slots. Read-only. Grounds the v2 delivery module
# and confirms the account is already primed (so v1 bypass is safe).
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/.session.env"

UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
CUST_ID=919291
URL="https://www-api.rami-levy.co.il/api/v2/site/clubs/customer/${CUST_ID}"

code=$(/usr/bin/curl -sS --max-time 30 -o /tmp/rl_addr.json -w '%{http_code}' \
  -X GET "$URL" \
  -H "ecomtoken: $RL_ECOMTOKEN" -H 'accept: application/json, text/plain, */*' \
  -H 'locale: he' -H 'origin: https://www.rami-levy.co.il' \
  -H 'referer: https://www.rami-levy.co.il/' -H "user-agent: $UA" -b "$RL_COOKIE")
echo "GET .../clubs/customer/${CUST_ID} -> HTTP $code"

python3 - <<'PY'
import json
SENSITIVE = {"email","phone","mobile","telephone","idnumber","id_number","identitycard",
             "identity_number","card","cvv","token","password","street","streetname",
             "street_number","streetnumber","housenumber","house_number","apartment",
             "apartmentnumber","zip","zipcode","postalcode","firstname","lastname",
             "first_name","last_name","name"}
MASK_TYPES = ("email","phone","mobile","telephone","token","card","cvv","password")

def mask(k, v):
    kk = k.lower()
    if kk in SENSITIVE or any(t in kk for t in MASK_TYPES):
        if isinstance(v, str) and "@" in v:
            return v[:3]+"***"+v[v.index("@"):]
        return "***"
    return v

def walk(obj, depth=0, maxdepth=4):
    pad = "  " * depth
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)) and v:
                if depth < maxdepth:
                    print(f"{pad}{k}:")
                    walk(v, depth+1, maxdepth)
                else:
                    print(f"{pad}{k}: <{type(v).__name__} len={len(v)}>")
            else:
                print(f"{pad}{k}: {mask(k, v)}")
    elif isinstance(obj, list):
        print(f"{pad}[list len={len(obj)}]")
        for i, v in enumerate(obj[:3]):
            if isinstance(v, dict):
                print(f"{pad}  [{i}] {{")
                walk(v, depth+2, maxdepth)
                print(f"{pad}  }}")
            else:
                print(f"{pad}  [{i}] {mask(str(i), v)}")

d = json.load(open("/tmp/rl_addr.json", encoding="utf-8", errors="replace"))
for section in ("user", "deliveryTimesCustomer", "order"):
    print("\n=== %s ===" % section)
    val = d.get(section)
    if val is None:
        print("  (absent)")
    else:
        walk({section: val})
PY
