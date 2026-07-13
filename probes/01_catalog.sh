#!/usr/bin/env bash
# Probe: anonymous catalog search.
# VERIFIED: POST /api/catalog with JSON body {q, aggs, store}. Public (no auth).
# Confirms response shape + that every field in our LLM-facing projection exists.
#
# Usage: ./01_catalog.sh [query] [store]
set -euo pipefail
Q="${1:-ברוקולי}"
STORE="${2:-331}"
BODY=$(python3 -c 'import json,sys; print(json.dumps({"q":sys.argv[1],"aggs":0,"store":sys.argv[2]}))' "$Q" "$STORE")

curl -sS -X POST 'https://www.rami-levy.co.il/api/catalog' \
  -H 'User-Agent: Mozilla/5.1 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15' \
  -H 'Accept: application/json' \
  -H 'Content-Type: application/json' \
  -H 'Referer: https://www.rami-levy.co.il/' \
  --data "$BODY" \
  | python3 -c '
import sys, json
d = json.load(sys.stdin)
print("status:", d.get("status"), "| total:", d.get("total"), "| q:", d.get("q"))
items = d.get("data") or []
print("returned:", len(items), "(showing first 6)")
print("--- projected (the only fields the LLM will see) ---")
for it in items[:6]:
    gs = it.get("gs") or {}
    nc  = gs.get("Net_Content") or {}
    proj = {
      "id":       it.get("id"),
      "name":     it.get("name"),
      "brand":    gs.get("BrandName"),
      "price":    (it.get("price") or {}).get("price"),
      "size":     nc.get("text"),
      "dept":     (it.get("department") or {}).get("name"),
      "group":    (it.get("group") or {}).get("name"),
      "subgroup": (it.get("subGroup") or {}).get("name"),
      "by_kilo":  (it.get("prop") or {}).get("by_kilo"),
      "avail_331": 331 in (it.get("available_in") or []),
    }
    print(proj)
'
