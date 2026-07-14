import json


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def save(path, entries):
    with open(path, "w") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)


def upsert_and_prune(entries, landed, dead_ids):
    """Merge landed {id,name} into the cache, pruning dead ids.
    - landed: items confirmed in the final cart (refresh/insert by id).
    - dead_ids: ids the server dropped this run (remove even if in landed).
    - other cached entries are left untouched."""
    dead = {int(d) for d in dead_ids}
    by_id = {int(e["id"]): {"id": int(e["id"]), "name": e["name"]}
             for e in entries if int(e["id"]) not in dead}
    for item in landed:
        iid = int(item["id"])
        if iid in dead:
            continue
        by_id[iid] = {"id": iid, "name": item["name"]}   # insert or refresh name
    return list(by_id.values())
