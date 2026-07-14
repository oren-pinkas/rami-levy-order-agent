from . import cart as cartmod, resolver, cache, llm


class Agent:
    """Deterministic orchestrator. The LLM is invoked only at the three call
    points (resolve_list / resolve_item→pick / actions); the loop, state, and
    termination are pure code. Idempotent: every POST sends the full cart map."""

    def __init__(self, sess, http, provider, cache_path, config):
        self.sess, self.http, self.provider = sess, http, provider
        self.cache_path, self.config = cache_path, config
        self._force_pending = None     # test hook

    def _resolve_pending(self, pending):
        # SEARCH + PICK for any pending item without a chosen id and without candidates
        for item in pending:
            if item.get("chosen_id") is None and item.get("candidates") is None:
                r = resolver.resolve_item(item["phrase"], item.get("qty", "1.00"),
                                          self.sess.store, self.http, self.provider,
                                          self.config["confidence_threshold"])
                if r["chosen_id"] is not None:
                    item["chosen_id"] = r["chosen_id"]
                else:
                    item["candidates"] = r["candidates"]

    def run(self, list_text, input_fn=input, render=print, max_iterations=20):
        c = cartmod.Cart()
        cache_entries = cache.load(self.cache_path)
        cartmod.clear(self.sess, http=self.http)

        if self._force_pending is not None:
            pending = [dict(p) for p in self._force_pending]
        else:
            r = resolver.resolve_list(list_text, cache_entries, self.provider)
            for x in r.resolved:
                c.add(x.id, x.qty)
            pending = [{"phrase": u.phrase, "qty": u.qty} for u in r.unresolved]

        dead = set()
        for _ in range(max_iterations):
            self._resolve_pending(pending)
            for item in pending:
                if item.get("chosen_id") is not None:
                    c.add(item["chosen_id"], item.get("qty", "1.00"))
            dead |= c.submit_and_diff(self.sess, http=self.http)
            for d in list(dead):                      # drop dead ids + seed re-resolve once
                c.drop(d)
                if not any(p.get("seed_dead") == d for p in pending):
                    name = next((e["name"] for e in cache_entries if e["id"] == d), str(d))
                    pending.append({"phrase": name, "qty": "1.00", "seed_dead": d})
            user_items, system_items = c.classify(c.last_response_items)
            render(user_items, system_items, pending)
            acts = llm.actions(self._snapshot(user_items), pending,
                               input_fn(), self.provider).actions
            if not acts:
                if not any(p.get("chosen_id") is None for p in pending):
                    break                             # clean termination
                render([], [], pending)               # stall: re-prompt
                continue
            self._apply(c, pending, acts)
        else:
            render(["(max iterations reached)"], [], pending)

        landed = [{"id": u["id"], "name": u["name"]}
                  for u in c.last_response_items if str(u["id"]) in c.items]
        cache.save(self.cache_path,
                   cache.upsert_and_prune(cache_entries, landed, dead))
        return c, dead

    @staticmethod
    def _snapshot(user_items):
        return [{"id": u["id"], "name": u["name"], "qty": u["quantity"]} for u in user_items]

    def _apply(self, c, pending, acts):
        for a in acts:
            if a.type == "pick" and a.id is not None:
                c.add(a.id, a.qty or "1.00")
            elif a.type == "drop" and a.ref is not None:
                c.drop(a.ref)
            elif a.type == "qty" and a.ref is not None:
                c.set_qty(a.ref, a.qty or "1.00")
            elif a.type == "search":
                pending.append({"phrase": a.query, "qty": a.qty or "1.00"})
            elif a.type == "skip":
                pending[:] = [p for p in pending if p.get("chosen_id") != a.ref]
