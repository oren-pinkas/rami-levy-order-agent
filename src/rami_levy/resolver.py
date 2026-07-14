from . import catalog, llm


def resolve_list(list_text, cache_entries, provider):
    return llm.resolve(list_text, cache_entries, provider)


def resolve_item(phrase, qty, store, http, provider, threshold=0.6):
    cands = catalog.search(phrase, store, http=http)
    pick = llm.pick(phrase, qty, cands, provider)
    if pick.chosen_id is not None and pick.confidence >= threshold:
        return {"chosen_id": pick.chosen_id, "candidates": []}
    return {"chosen_id": None, "candidates": cands[:3]}
