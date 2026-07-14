"""Phase 3 checkpoint: full loop end-to-end via the cursor provider.
Seeds the cache so RESOLVE hits and the run terminates cleanly, then builds the
cart, writes the cache, and opens /he/dashboard/checkout. Leaves the item in
the cart (clear it after verifying). Run: python3 scripts/phase3_live_check.py
"""
import json, webbrowser, httpx
from rami_levy import session, agent, llm, cache

config = json.load(open("config.json"))
# seed cache → RESOLVE cache-hit → clean terminate on a no-op input
cache.save(config["cache_path"], [{"id": 374783, "name": "ברוקולי 800גר רמי לוי"}])

http = httpx.Client()
sess = session.Session.from_env(config["session_env_path"], http=http,
                                supply_at_offset_days=config["supply_at_offset_days"])
provider = llm.make_provider(config)
a = agent.Agent(sess, http, provider, config["cache_path"], config)


def show(user, system, pending):
    print("cart:", [(u["quantity"], u["name"], u.get("price")) for u in user],
          "| system:", [(s["name"], s.get("price")) for s in system],
          "| pending:", [p["phrase"] for p in pending if p.get("chosen_id") is None])


c, dead = a.run("ברוקולי", input_fn=lambda: "looks good, ship it", render=show)
print("final cart ids:", list(c.items), "| dead:", dead)
print("cache after:", cache.load(config["cache_path"]))
webbrowser.open("https://www.rami-levy.co.il/he/dashboard/checkout")
print("opened /he/dashboard/checkout — verify the broccoli appears.")
