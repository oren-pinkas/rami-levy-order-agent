import json
import re
import subprocess
import tempfile
from typing import Literal

from pydantic import BaseModel, ValidationError

# --- Pydantic models (the schema enforced at every call point) ---


class Resolved(BaseModel):
    id: int
    qty: str = "1.00"


class Unresolved(BaseModel):
    phrase: str
    qty: str = "1.00"


class ResolveOut(BaseModel):
    resolved: list[Resolved]
    unresolved: list[Unresolved]


class PickOut(BaseModel):
    chosen_id: int | None = None
    confidence: float
    reason: str


class Action(BaseModel):
    type: Literal["pick", "drop", "qty", "search", "skip"]
    id: int | None = None       # pick: product id
    qty: str | None = None      # pick/qty: "1.00"
    ref: int | None = None      # drop/qty: the cart item id
    query: str | None = None    # search: a new phrase


class ActionsOut(BaseModel):
    actions: list[Action]


# --- Provider seam ---


class LlmProvider:
    def call(self, system, user_text, out_model, thinking=None):
        raise NotImplementedError


class ClaudeCliProvider(LlmProvider):
    """Default. Shells out to `claude -p --json-schema` (verified to return
    validated JSON). Runs from a temp cwd so no project CLAUDE.md leaks in.
    Auth/provider is whatever `claude` resolves to — subscription quota by
    default. `thinking` is ignored here (the CLI manages its own)."""

    def call(self, system, user_text, out_model, thinking=None):
        schema = json.dumps(out_model.model_json_schema())
        prompt = user_text
        for attempt in range(2):
            proc = subprocess.run(
                ["claude", "-p", "--output-format", "json",
                 "--system-prompt", system, "--json-schema", schema, prompt],
                capture_output=True, text=True, cwd=tempfile.mkdtemp(), timeout=180,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"claude -p failed (rc={proc.returncode}): "
                    f"stderr={proc.stderr[:300]!r} stdout={proc.stdout[:300]!r}"
                )
            env = json.loads(proc.stdout)
            data = env.get("structured_output")
            if data is None:
                data = json.loads(env["result"])
            try:
                return out_model.model_validate(data)
            except ValidationError as e:
                if attempt:
                    raise
                prompt = (user_text + f"\n\nPrevious output failed validation: {e}. "
                          "Output valid JSON matching the schema only.")
        raise RuntimeError("unreachable")


def _extract_json(text):
    """Pull a JSON object out of model output that may have prose/fences
    (cursor-agent has no schema enforcement)."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else json.loads(text)


class CursorCliProvider(LlmProvider):
    """Shells out to `cursor-agent -p --mode ask --output-format json --trust`
    (verified). cursor-agent has no --json-schema, so the schema is put in the
    prompt and the `result` is parsed + Pydantic-validated, retrying once on
    failure. Runs from a temp cwd with --trust to avoid workspace/consent
    prompts. Auth is whatever `cursor-agent` resolves to (Cursor login)."""

    def __init__(self, model=None):
        self.model = model

    def call(self, system, user_text, out_model, thinking=None):
        schema = json.dumps(out_model.model_json_schema())
        prompt = (f"{system}\n\n---\n\nRespond with ONLY a JSON object matching this "
                  f"JSON schema (no prose, no markdown fences):\n{schema}\n\n---\n\n"
                  f"{user_text}")
        cmd = ["cursor-agent", "-p", "--mode", "ask", "--output-format", "json", "--trust"]
        if self.model:
            cmd += ["--model", self.model]
        for attempt in range(2):
            proc = subprocess.run(cmd + [prompt], capture_output=True, text=True,
                                  cwd=tempfile.mkdtemp(), timeout=240)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"cursor-agent failed (rc={proc.returncode}): "
                    f"stderr={proc.stderr[:300]!r} stdout={proc.stdout[:300]!r}")
            env = json.loads(proc.stdout)
            if env.get("is_error"):
                raise RuntimeError(f"cursor-agent error: {env.get('result', '')[:300]!r}")
            try:
                data = json.loads(env["result"])
            except Exception:
                data = _extract_json(env["result"])
            try:
                return out_model.model_validate(data)
            except ValidationError as e:
                if attempt:
                    raise
                prompt = (f"{user_text}\n\nPrevious output failed validation: {e}. "
                          "Output valid JSON matching the schema only.")
        raise RuntimeError("unreachable")


class AnthropicApiProvider(LlmProvider):
    def __init__(self, client, model):
        self.client, self.model = client, model

    def call(self, system, user_text, out_model, thinking=None):
        kw = dict(model=self.model, max_tokens=2048, system=system,
                  messages=[{"role": "user", "content": user_text}],
                  output_format=out_model)
        if thinking:
            kw["thinking"] = thinking
        return self.client.messages.parse(**kw).parsed_output


def make_provider(config):
    kind = config.get("llm_provider", "cursor")
    if kind == "api":
        import anthropic
        return AnthropicApiProvider(anthropic.Anthropic(), config["model"])
    if kind == "cli":
        return ClaudeCliProvider()
    if kind == "cursor":
        return CursorCliProvider(config.get("cursor_model"))
    raise ValueError(f"unknown llm_provider: {kind!r}")


# --- The three call points ---

_RESOLVE_SYS = (
    "You match a free-text shopping list to a product cache. For each list "
    "item, if a cached product name is clearly the same product, put its id in "
    "`resolved` (with qty, default '1.00'). Everything else goes in "
    "`unresolved`. Return only the structured object."
)


def resolve(list_text, cache_entries, provider):
    user = (f"CACHE (id, name): {json.dumps(cache_entries, ensure_ascii=False)}\n\n"
            f"SHOPPING LIST:\n{list_text}")
    return provider.call(_RESOLVE_SYS, user, ResolveOut)


_PICK_SYS = (
    "Pick the single product that matches the user's phrase. Choose the best "
    "`chosen_id` from the candidates and set `confidence` (0..1). If none "
    "clearly matches, set `chosen_id` null and confidence low. Return only the "
    "object."
)


def pick(phrase, qty, candidates, provider):
    user = (f"PHRASE: {phrase} (qty {qty})\nCANDIDATES:\n"
            f"{json.dumps(candidates, ensure_ascii=False)}")
    return provider.call(_PICK_SYS, user, PickOut)


_ACT_SYS = (
    "Translate the user's free-text instruction into a list of cart actions. "
    "Types: pick (add/choose id with qty), drop (remove item by ref id), qty "
    "(change qty of ref id), search (add a new unresolved phrase), skip (drop "
    "an unresolved item by ref). If the instruction makes no changes, return "
    "an empty actions list. Return only the object."
)


def actions(cart_snapshot, pending_snapshot, user_text, provider):
    user = (f"CART:\n{json.dumps(cart_snapshot, ensure_ascii=False)}\n"
            f"PENDING:\n{json.dumps(pending_snapshot, ensure_ascii=False)}\n"
            f"USER:\n{user_text}")
    return provider.call(_ACT_SYS, user, ActionsOut, thinking={"type": "adaptive"})
