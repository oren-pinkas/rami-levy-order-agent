"""Phase 1 checkpoint: live validation against the real Rami Levy APIs.
Loads the session, searches, builds a cart, detects a dead id, and clears.
Leaves the cart empty. Run: python3 scripts/phase1_live_check.py
"""
import httpx
from rami_levy import session, catalog, cart

http = httpx.Client()
sess = session.Session.from_env("probes/.session.env", http=http)
print(f"uid={sess.uid} store={sess.store} supplyAt={sess.supply_at}")
assert sess.store == "412", f"unexpected store {sess.store}"

cands = catalog.search("ברוקולי", sess.store, http=http)
print(f"search 'ברוקולי' → {len(cands)} candidates; first='{cands[0]['name']}' (id {cands[0]['id']})")
assert cands, "no candidates returned"

c = cart.Cart()
c.add(cands[0]["id"], "1.00")
dead = c.submit_and_diff(sess, http=http)
ids = {i["id"] for i in c.last_response_items}
print(f"after add → dead={dead} items={[(i['id'], i['name']) for i in c.last_response_items]}")
assert cands[0]["id"] in ids, "chosen item did not land"
assert 164854 in ids, "delivery fee not injected"

c.add("99999999", "1.00")  # bogus → should be dropped
dead = c.submit_and_diff(sess, http=http)
print(f"after bogus 99999999 → dead={dead}")
assert "99999999" in dead, "bogus id not detected as dead"

cart.clear(sess, http=http)
empty = cart.Cart()
empty.submit_and_diff(sess, http=http)
user_leftover = [i["id"] for i in empty.last_response_items if i["id"] != 164854]
print(f"after clear → remaining user items={user_leftover}")
assert user_leftover == [], "cart not cleared"

print("PHASE 1 CHECK PASSED ✅")
