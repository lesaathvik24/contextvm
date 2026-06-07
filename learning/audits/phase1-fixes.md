# Phase 1 Bug Fixes — Audit Response

## Bugs Fixed

### 1. Drop `"tool"` from `Role` (user-bugs #1, arch #1)
- `src/contextvm/message.py:4` — `Role = Literal["system", "user", "assistant"]`
- `src/contextvm/store.py` — removed `add_tool` method
- `tests/unit/test_message.py` — replaced `test_constructs_each_role` loop; added `test_tool_role_is_not_valid`
- `tests/unit/test_store.py` — removed `add_tool` from `test_created_turn_increments_per_conversational_turn`; added `test_no_add_tool_helper`
- `tests/unit/test_importance.py` — removed `"tool"` from scoring loop test

### 2. `tokens: int` non-optional (arch #3)
- `src/contextvm/message.py:12` — `tokens: int` (was `int | None`)
- `src/contextvm/store.py:add()` remains the single constructor that computes tokens
- All `Message(...)` test calls updated to pass `tokens=N` (non-None)
- **Cross-agent note for Agent B:** `policies/base.py:total_tokens` can now be simplified to `sum(m.tokens for m in messages)` — the `None`-fallback branch is dead code.

### 3. `content` boundary validation (user-bugs #2, #3, #4)
- `src/contextvm/store.py:add()` — raises `TypeError("content must be str, got {type!r}")` before token computation
- Traceback no longer leaks `tokens.py` internals
- `tests/unit/test_store.py` — `test_add_rejects_non_str_content` tests `None`, list, int

### 4. `tokens.count` boundary validation (user-bugs #5)
- `src/contextvm/tokens.py:count()` — raises `TypeError("count() requires Message or str, got {type!r}")` for non-str/non-Message
- `tests/unit/test_tokens.py` — four tests for `None`, `dict`, `int`, `list`

### 5. CJK undercount (user-bugs #6)
- `src/contextvm/tokens.py` — `_split_cjk()` separates CJK from Latin chars; CJK costs `1.5 tokens/char`, Latin uses `3.8 chars/token`
- Covered ranges: Hiragana, Katakana, CJK Unified Ideographs (main + Ext A + Ext B), Hangul Syllables
- `tests/unit/test_tokens.py` — `test_cjk_counts_higher_than_latin_same_length`, `test_cjk_roughly_1_5_tokens_per_char`, `test_mixed_cjk_latin`

### 6. Multiple system messages — fail loud (user-bugs #7, arch #4)
- `src/contextvm/store.py` — `_has_system: bool` flag; `add()` raises `ValueError("multiple system messages not supported in v0.1; pass a single system prompt")` on second `add_system`
- Deleted `test_to_anthropic_payload_joins_multiple_system_messages` (locked undocumented behavior)
- Deleted `test_created_turn_is_zero_for_system_only` second `add_system` call; replaced with single-system test
- Added `test_multiple_system_messages_raises`

### 7. Public re-exports (user-bugs API discoverability)
- `src/contextvm/__init__.py` — exports `Message`, `MessageStore`, `BudgetExceededError`; defines `__all__`
- `tests/unit/test_store.py` — `test_public_imports_from_package_root`

### 8. `to_anthropic_payload` optional `messages` param (arch seam)
- `src/contextvm/store.py:to_anthropic_payload(messages=None)` — defaults to `self._messages`, accepts a filtered list
- `tests/unit/test_store.py` — `test_to_anthropic_payload_accepts_filtered_messages`

### 9. Frozen dataclass + shallow tuple (arch #5)
- `src/contextvm/message.py` — `@dataclass(frozen=True)`; `metadata: dict[str, MetadataValue]` (no `Any`)
- `src/contextvm/store.py:messages` — returns `tuple[Message, ...]` instead of deep-copied list
- `pin()`/`unpin()` use `object.__setattr__` to mutate `pinned` on frozen instances
- `add()` returns the live `Message`; metadata mutations in-place still work (dict is not re-bound)
- Added `MessageStore.set_metadata(index, key, value)` helper

### 10. `pin`/`unpin` fail loud on already-pinned/unpinned (user-bugs #8)
- `src/contextvm/store.py:pin()` raises `ValueError("message at index N is already pinned")`
- `src/contextvm/store.py:unpin()` raises `ValueError("message at index N is already unpinned")`
- Tests: `test_pin_already_pinned_raises`, `test_unpin_already_unpinned_raises`

### 11. Empty store `pin` error message (user-bugs error quality)
- `src/contextvm/store.py:_require_valid_index()` — special-cases empty store: `IndexError("store is empty; cannot pin")`
- Test: `test_pin_on_empty_store_raises_informative_error`

### 12. `add()` ergonomics
- Kept `add()` returning `Message` (the lower-friction option)
- `pin()` does not yet accept a `Message` directly — deferred; phase 3 adapter can add this

## Deferred

- **`pin()` accepting `Message` directly** — lower priority; not yet needed before Phase 3 adapter
- **Role-ordering validation** (arch: no alternation enforcement) — deferred to Phase 3 where the adapter has full conversation context; documented in store.py docstring
- **`total_tokens` in store** — arch recommends `MessageStore.total_tokens()`; policies currently use `policies/base.total_tokens()`. Deferred as Agent B owns that layer.

## Cross-Agent Coordination Notes (Agent B)

- **`tokens: int` is now non-optional.** Drop the `None`-fallback in `policies/base.py:total_tokens` (line 20). Simplify to `sum(m.tokens for m in messages)`.
- **`messages` property now returns `tuple[Message, ...]`**, not `list[Message]`. Update any Agent B code that calls `list(...)` methods on it.
- **`Message` is now `frozen=True`.** Policies must not attempt to mutate message fields. `fit()` should return a sublist (by index) or new copies — both are valid since frozen messages are safe to reference directly.
- **`add_tool` is removed.** Any policy test fixtures that used `add_tool` need updating.
- **`to_anthropic_payload(messages=list)` seam is ready.** The adapter can pass `policy.fit(store.messages, budget)` directly.

## Final Status

| Check | Result |
|---|---|
| `uv run ruff check .` | All checks passed |
| `uv run mypy --strict src` | Success: no issues found in 10 source files |
| `uv run pytest` | 131 passed, 1 skipped |
| `message.py` coverage | 100% |
| `store.py` coverage | 98% (1 line: TypeError for invalid policy arg) |
| `tokens.py` coverage | 100% |
