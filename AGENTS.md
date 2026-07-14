# Rami Levy Order Agent

CLI tool: free-text shopping list → Rami Levy cart via APIs → handoff at
`/he/dashboard/checkout`. Never touches payment. See
`docs/2026-07-13-design.md` for the full design (the source of truth for
behavior) and `docs/2026-07-14-implementation-plan.md` for the build plan.

## Conventions
- Python ≥ 3.11. TDD: write the failing test first.
- Conventional commits: `fix|feat|perf: description` (no scope, <72 chars).
- Never commit secrets. `probes/.session.env` holds the auth bundle
  (ecomtoken + cookie) and is gitignored.
- `store` comes from `deliveryTimesCustomer.store_id` at runtime — never hardcode.
- All LLM output is schema-enforced: `claude -p --json-schema` (default) or
  `messages.parse` (API provider) — both return validated Pydantic instances.
- Cart POST is replace-semantics; dead/wrong-store ids are silently dropped —
  detect by diffing sent vs returned ids.
