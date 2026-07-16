# HANDOFF — Rami Levy Order Agent (2026-07-15)

Read this first when picking up the project. (Also see the auto-injected project
memory `project_rami_levy_agent.md`.)

## Status: v1 DONE; agent-native mode on `feat/agent-native-mode`

- **Repo:** `~/Oren/lab/rami-levy-order-agent`
- **v1 CLI** on `main`: free-text list → cart → checkout handoff. 36 unit tests +
  gated live smoke. Deterministic orchestrator; LLM at RESOLVE / PICK / ACTIONS.
- **Agent-native mode** (this branch): session model runs the loop; Rami Levy ops
  are tool subcommands (`python3 -m rami_levy.tools …`); skill at
  `skills/rami-levy-shop/SKILL.md`. Install symlink: `./scripts/install-skill.sh`.

## Decisions locked (agent-native)

1. **Cart:** high-level `cart-add` / `cart-drop` / `cart-show` / `cart-clear` —
   tool keeps mirror in `.rami-levy-state.json`, posts full map, reports dead ids.
2. **Pref cache:** create if missing; resolve `--path` or `./cache.json` in cwd.
3. **Skill:** lives in repo; symlink into `~/.claude/skills/` and
   `~/.cursor/skills/` via `./scripts/install-skill.sh`.
4. **Search:** projected fields + top-N (default 10).

## Run / test

```
cd ~/Oren/lab/rami-levy-order-agent
python3 -m pytest -q                 # unit (live deselected)
PYTHONPATH=src python3 -m rami_levy.tools session
PYTHONPATH=src python3 -m rami_levy.tools search "חלב"
PYTHONPATH=src python3 -m rami_levy.tools cart-add <id>
PYTHONPATH=src python3 -m rami_levy.tools open-checkout
./scripts/install-skill.sh           # symlink skill globally
python3 -m rami_levy.cli "חלב"       # v1 CLI still works
```

## LLM provider (v1 CLI only)

`config.json: "llm_provider"` — `"cursor"` (default), `"cli"`, or `"api"`.
Agent-native mode uses no subprocess LLM.

## Session / auth

- Auth: gitignored `probes/.session.env`. Refresh ~60 days:
  `./probes/extract_session.sh` from a copied cart cURL.
- uid 919291, store from `deliveryTimesCustomer.store_id` (cached after `session`).

## Verified API gotchas (do not re-derive — see design doc)

- Cart POST replace semantics; dead ids silently dropped — diff sent vs returned.
- Delivery fee auto-injected — never re-post.
- `supplyAt` required; `store` must match customer store_id.
- Catalog `POST /api/catalog` (anonymous).

## Conventions

Python ≥ 3.11. Conventional commits `fix|feat|perf: …` (no scope). Never commit
secrets. See `AGENTS.md`.
