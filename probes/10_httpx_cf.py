#!/usr/bin/env python3
"""Probe: does httpx pass Rami Levy's Cloudflare on the authed cart endpoint?
curl is proven to work; httpx uses a different TLS stack and is unverified.
POSTs a benign clear (items:{}) with ecomtoken+cookie. 200 => httpx is fine
and the plan can use idiomatic httpx; 403/blocked => fall back to curl-backed.
"""
import re, sys, json, httpx

# parse probes/.session.env  (export KEY='value')
env = {}
with open(sys.argv[1] if len(sys.argv) > 1 else "probes/.session.env") as f:
    for line in f:
        m = re.match(r"^export (\w+)='(.*)'\s*$", line)
        if m:
            env[m.group(1)] = m.group(2)

headers = {
    "ecomtoken": env["RL_ECOMTOKEN"],
    "cookie": env["RL_COOKIE"],
    "accept": "application/json, text/plain, */*",
    "content-type": "application/json;charset=UTF-8",
    "locale": "he",
    "origin": "https://www.rami-levy.co.il",
    "referer": "https://www.rami-levy.co.il/",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
}
body = {"store": "412", "isClub": 0, "supplyAt": "2026-07-16T00:00:00.000Z",
        "items": {}, "meta": None}

try:
    r = httpx.post("https://www.rami-levy.co.il/api/v2/cart",
                   headers=headers, json=body, timeout=30.0)
    print("HTTP", r.status_code, "| content-type:", r.headers.get("content-type"))
    print("body head:", r.text[:160])
    try:
        d = r.json()
        print("parsed keys:", list(d.keys())[:8], "| items:", d.get("items"))
    except Exception:
        print("(not JSON — likely a Cloudflare challenge page)")
except Exception as e:
    print("ERROR:", type(e).__name__, e)
