"""Agent-native tool CLI: JSON stdout, no LLM. Run: python3 -m rami_levy.tools <cmd>"""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

import httpx

from . import cache, cart as cartmod, catalog, session, state

CHECKOUT_URL = "https://www.rami-levy.co.il/he/dashboard/checkout"
DEFAULT_SEARCH_LIMIT = 10
DEFAULT_CACHE_NAME = "cache.json"
DEFAULT_CONFIG = "config.json"


def _emit(obj, exit_code=0):
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    raise SystemExit(exit_code)


def _err(msg, exit_code=1):
    _emit({"error": msg}, exit_code)


def _load_config(path: Path | None) -> dict:
    p = path or Path(DEFAULT_CONFIG)
    if not p.is_file():
        return {}
    with open(p) as f:
        return json.load(f)


def resolve_cache_path(explicit: str | None, state_data: dict | None = None) -> Path:
    """Explicit path → else state cache_path → else ./cache.json (create if missing)."""
    if explicit:
        p = Path(explicit)
    elif state_data and state_data.get("cache_path"):
        p = Path(state_data["cache_path"])
    else:
        p = Path(DEFAULT_CACHE_NAME)
    if not p.is_file():
        cache.save(p, [])
    return p


def _require_store(st: dict) -> str:
    store = st.get("store")
    if not store:
        _err("no session: run `session` first")
    return str(store)


def _session_from_state(st: dict) -> session.Session:
    env_path = st.get("session_env_path")
    if not env_path:
        _err("state missing session_env_path: run `session` first")
    env = session.load_env(env_path)
    headers = session.build_headers(env)
    uid = session.decode_uid(env["RL_ECOMTOKEN"])
    store = _require_store(st)
    supply_at = st.get("supply_at") or session._supply_at()
    return session.Session(
        env["RL_ECOMTOKEN"], env["RL_COOKIE"], uid, store, supply_at, headers,
    )


def _cart_from_state(st: dict) -> cartmod.Cart:
    c = cartmod.Cart()
    c.items = {str(k): str(v) for k, v in (st.get("items") or {}).items()}
    c.last_response_items = st.get("last_response_items") or []
    return c


def _write_cart_to_state(st: dict, c: cartmod.Cart, dead) -> None:
    st["items"] = dict(c.items)
    st["last_response_items"] = c.last_response_items
    user, system = c.classify(c.last_response_items)
    st["last_user_items"] = [
        {"id": u["id"], "name": u["name"], "qty": u.get("quantity"), "price": u.get("price")}
        for u in user
    ]
    st["last_system_items"] = [
        {"id": s["id"], "name": s["name"], "price": s.get("price")} for s in system
    ]
    st["dead_ids"] = sorted(int(d) for d in dead)
    state.save(st)


def _cart_snapshot(st: dict, dead=None) -> dict:
    return {
        "items": st.get("items") or {},
        "user": st.get("last_user_items") or [],
        "system": st.get("last_system_items") or [],
        "dead_ids": dead if dead is not None else (st.get("dead_ids") or []),
    }


def cmd_session(args):
    cfg = _load_config(Path(args.config) if args.config else None)
    env_path = args.env or cfg.get("session_env_path") or "probes/.session.env"
    offset = cfg.get("supply_at_offset_days", 2)
    http = httpx.Client()
    sess = session.Session.from_env(env_path, http=http, supply_at_offset_days=offset)
    st = state.load()
    st.update({
        "store": sess.store,
        "supply_at": sess.supply_at,
        "uid": sess.uid,
        "session_env_path": env_path,
        "cache_path": str(resolve_cache_path(args.cache, st)),
        "items": {},
        "last_response_items": [],
        "last_user_items": [],
        "last_system_items": [],
        "dead_ids": [],
    })
    state.save(st)
    _emit({"uid": sess.uid, "store": sess.store, "supply_at": sess.supply_at,
           "state": str(state.default_path()), "cache_path": st["cache_path"]})


def cmd_search(args):
    st = state.load()
    store = args.store or _require_store(st)
    limit = args.limit if args.limit is not None else DEFAULT_SEARCH_LIMIT
    http = httpx.Client()
    results = catalog.search(args.query, store, http=http, limit=limit)
    _emit({"query": args.query, "store": str(store), "limit": limit, "results": results})


def cmd_cache_load(args):
    st = state.load()
    path = resolve_cache_path(args.path, st)
    st["cache_path"] = str(path)
    state.save(st)
    entries = cache.load(path)
    _emit({"path": str(path), "entries": entries})


def cmd_cache_save(args):
    st = state.load()
    path = resolve_cache_path(args.path, st)
    entries = cache.load(path)
    landed = st.get("last_user_items") or []
    dead = st.get("dead_ids") or []
    updated = cache.upsert_and_prune(entries, landed, dead)
    cache.save(path, updated)
    st["cache_path"] = str(path)
    state.save(st)
    _emit({"path": str(path), "entries": updated, "landed": len(landed), "dead": dead})


def cmd_cart_add(args):
    st = state.load()
    http = httpx.Client()
    sess = _session_from_state(st)
    c = _cart_from_state(st)
    qty = args.qty if args.qty is not None else "1.00"
    c.add(args.id, qty)
    dead = c.submit_and_diff(sess, http=http)
    for d in dead:
        c.drop(d)
    _write_cart_to_state(st, c, dead)
    out = _cart_snapshot(st, dead=sorted(int(d) for d in dead))
    out["added"] = {"id": int(args.id), "qty": qty}
    _emit(out)


def cmd_cart_drop(args):
    st = state.load()
    http = httpx.Client()
    sess = _session_from_state(st)
    c = _cart_from_state(st)
    c.drop(args.id)
    dead = c.submit_and_diff(sess, http=http)
    for d in dead:
        c.drop(d)
    _write_cart_to_state(st, c, dead)
    out = _cart_snapshot(st, dead=sorted(int(d) for d in dead))
    out["dropped"] = int(args.id)
    _emit(out)


def cmd_cart_show(args):
    st = state.load()
    _require_store(st)
    _emit(_cart_snapshot(st))


def cmd_cart_clear(args):
    st = state.load()
    http = httpx.Client()
    sess = _session_from_state(st)
    data = cartmod.clear(sess, http=http)
    c = cartmod.Cart()
    # Mirror stays empty; stash real POST response so we don't lie about clear.
    # With empty posted map, classify() puts every returned line under system
    # (delivery fee + any uncleared leftovers).
    c.last_response_items = data.get("items") or []
    _write_cart_to_state(st, c, set())
    out = _cart_snapshot(st, dead=[])
    out["remaining"] = [
        {"id": i["id"], "name": i.get("name"), "price": i.get("price"),
         "qty": i.get("quantity")}
        for i in c.last_response_items
    ]
    _emit(out)


def cmd_open_checkout(args):
    webbrowser.open(CHECKOUT_URL)
    _emit({"opened": CHECKOUT_URL})


def build_parser():
    p = argparse.ArgumentParser(prog="rami_levy.tools",
                                description="Rami Levy agent-native tools (JSON stdout)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("session", help="Load auth + resolve store; reset local cart mirror")
    s.add_argument("--env", help="path to probes/.session.env")
    s.add_argument("--config", help="path to config.json")
    s.add_argument("--cache", help="preference cache path")
    s.set_defaults(func=cmd_session)

    s = sub.add_parser("search", help="Catalog search (projected fields, top-N)")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=None)
    s.add_argument("--store", help="override store id (default: cached from session)")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("cache-load", help="Load preference cache (create empty if missing)")
    s.add_argument("--path", help="cache file path (default: ./cache.json or state)")
    s.set_defaults(func=cmd_cache_load)

    s = sub.add_parser("cache-save", help="Upsert landed cart items into preference cache")
    s.add_argument("--path", help="cache file path")
    s.set_defaults(func=cmd_cache_save)

    s = sub.add_parser("cart-add", help="Add/update id in cart mirror, POST full map")
    s.add_argument("id", type=int)
    s.add_argument("qty", nargs="?", default=None)
    s.set_defaults(func=cmd_cart_add)

    s = sub.add_parser("cart-drop", help="Drop id from cart mirror, POST full map")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_cart_drop)

    s = sub.add_parser("cart-show", help="Show local cart mirror + last response")
    s.set_defaults(func=cmd_cart_show)

    s = sub.add_parser("cart-clear", help="Clear remote cart + local mirror")
    s.set_defaults(func=cmd_cart_clear)

    s = sub.add_parser("open-checkout", help="Open checkout in browser (never pays)")
    s.set_defaults(func=cmd_open_checkout)

    return p


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except SystemExit:
        raise
    except FileNotFoundError as e:
        _err(f"file not found: {e.filename or e}")
    except Exception as e:
        _err(str(e))


if __name__ == "__main__":
    main()
