"""Phase 2 checkpoint: resolve a free-text list end-to-end via claude -p.
Exercises RESOLVE (cache match) and, for misses, SEARCH (real catalog) + PICK
(claude -p). Does NOT build a cart or write cache. Run: python3 scripts/phase2_live_check.py
"""
import json, httpx
from rami_levy import session, resolver, llm

config = json.load(open("config.json"))
http = httpx.Client()
sess = session.Session.from_env(config["session_env_path"], http=http)
provider = llm.make_provider(config)   # ClaudeCliProvider → claude -p

# synthetic cache so we exercise a cache HIT on broccoli + a MISS on milk
cache_entries = [{"id": 374783, "name": "ברוקולי 800גר רמי לוי"}]
list_text = "ברוקולי, חלב"

print(f"LIST: {list_text!r}  (store {sess.store}, provider {type(provider).__name__})")
r = resolver.resolve_list(list_text, cache_entries, provider)
print("RESOLVE → resolved:", [(x.id, x.qty) for x in r.resolved],
      "| unresolved:", [u.phrase for u in r.unresolved])

for u in r.unresolved:
    res = resolver.resolve_item(u.phrase, u.qty, sess.store, http, provider,
                                threshold=config["confidence_threshold"])
    print(f"  {u.phrase!r} → chosen={res['chosen_id']} "
          f"top3={[(c['id'], c['name']) for c in res['candidates']]}")

print("PHASE 2 CHECK DONE")
