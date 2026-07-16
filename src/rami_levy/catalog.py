from . import rami_http

URL = "https://www.rami-levy.co.il/api/catalog"


def project(raw, store):
    if int(store) not in (raw.get("available_in") or []):
        return None
    gs = raw.get("gs") or {}
    nc = gs.get("Net_Content") or {}
    brand = gs.get("BrandName") or None
    return {
        "id": raw["id"],
        "name": raw["name"],
        "brand": brand,
        "price": (raw.get("price") or {}).get("price"),
        "size": nc.get("text"),
        "dept": (raw.get("department") or {}).get("name"),
        "group": (raw.get("group") or {}).get("name"),
        "subgroup": (raw.get("subGroup") or {}).get("name"),
        "by_kilo": bool((raw.get("prop") or {}).get("by_kilo")),
    }


def search(phrase, store, http=None, limit=None):
    body = {"q": phrase, "aggs": 0, "store": str(store)}
    data = rami_http.post_json(URL, {"user-agent": "rami-levy-agent"}, body, client=http)
    out = []
    for raw in data.get("data") or []:
        p = project(raw, str(store))
        if p is not None:
            out.append(p)
            if limit is not None and len(out) >= limit:
                break
    return out
