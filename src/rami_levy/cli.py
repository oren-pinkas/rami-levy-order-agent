import sys
import json
import webbrowser

from . import session, agent as agentmod, llm


def read_list(argv):
    rest = argv[1:]
    if rest:
        return " ".join(rest)
    return sys.stdin.read()


def render(user_items, system_items, pending):
    print("--- cart ---")
    for u in user_items:
        print(f"  {u['quantity']} x {u['name']}  ({u.get('price')}₪)")
    for s in system_items:
        print(f"  [system] {s['name']}  ({s.get('price')}₪)")
    unresolved = [p for p in pending if p.get("chosen_id") is None]
    if unresolved:
        print("--- needs your pick ---")
        for p in unresolved:
            cands = p.get("candidates") or []
            cs = ", ".join(f"{c['id']}:{c['name']}" for c in cands) or "(no candidates)"
            print(f"  {p['phrase']}  →  {cs}")
    print("(describe edits, or just press Enter when done)")


def main(argv=None):
    argv = argv if argv is not None else sys.argv
    config = json.load(open("config.json"))
    import httpx
    http = httpx.Client()
    sess = session.Session.from_env(config["session_env_path"], http=http,
                                    supply_at_offset_days=config["supply_at_offset_days"])
    provider = llm.make_provider(config)   # "cursor" (default), "cli" (claude -p), or "api"
    a = agentmod.Agent(sess, http, provider, config["cache_path"], config)
    a.run(read_list(argv))
    webbrowser.open("https://www.rami-levy.co.il/he/dashboard/checkout")
    print("Opened checkout — finalize delivery + payment in the browser.")


if __name__ == "__main__":
    main()
