# EXECUTION_PLAN.md — ContextVM Work Breakdown

> **The single source of truth for what is done and what is next.**
> Read `AGENTS.md` first. Then work the lowest-numbered `[ ]` task whose dependencies are all `[x]`.
> Update checkboxes as you go (rules in `AGENTS.md` §10). What to build = `PROJECT.md`.

## Status legend

`[ ]` todo · `[~]` in progress · `[x]` done · `[!]` blocked (note reason inline)

## Task schema

Each task is one focused, reviewable change. Fields:

- **Depends on** — tasks that must be `[x]` first.
- **Files** — exact paths to create/edit.
- **Goal** — one sentence.
- **Implementation notes** — key signatures/decisions (cross-refs to `PROJECT.md`).
- **Test cases** — the specific cases that must exist and pass (write these first; `tdd`).
- **Skills** — which skills to invoke (`AGENTS.md` §8).
- **Done when** — task-specific acceptance criteria, on top of the global DoD (`AGENTS.md` §4).

---

## Progress overview

- [x] Phase 0 — Bootstrap & tooling
- [x] Phase 1 — Core domain *(audit-hardened — see `learning/audits/phase1-fixes.md`)*
- [x] Phase 2 — Policies & errors *(audit-hardened — see `learning/audits/phase2-fixes.md`)*
- [ ] Phase 3 — Adapter & integration
- [ ] Phase 4 — Eval harness (the differentiator)
- [ ] Phase 5 — Docs & demo
- [ ] Phase 6 — Release & launch

(Flip a phase to `[x]` only when all its tasks, including its review checkpoint, are `[x]`.)

---

## Phase 0 — Bootstrap & tooling

Goal: a clean, buildable, lint/type/test-green empty repo with CI wired. No library code yet.

### [x] T0.1 — Initialize git + ignore rules
- **Depends on:** none
- **Files:** `.gitignore`, `.env.example`
- **Goal:** Version control with secrets and build artifacts excluded.
- **Implementation notes:** `git init`. `.gitignore` covers `.venv/`, `__pycache__/`, `*.pyc`,
  `.env`, `dist/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `evals/results/**/traces/`
  large outputs only if desired (keep small JSONL committed). `.env.example` lists
  `ANTHROPIC_API_KEY=` and `CONTEXTVM_BUDGET_USD=30` with no real values.
- **Test cases:** N/A (tooling). Verify `.env` is ignored: `git check-ignore .env` returns `.env`.
- **Skills:** —
- **Done when:** `git status` is clean except intended files; `.env` is git-ignored; first
  commit `chore: initialize repository` exists.

### [x] T0.2 — Project scaffold with uv + pyproject
- **Depends on:** T0.1
- **Files:** `pyproject.toml`, `uv.lock`, `src/contextvm/__init__.py` (empty re-export stub)
- **Goal:** Installable package skeleton with pinned dependencies.
- **Implementation notes:** `uv init --python 3.11`. Build backend = hatchling, `src/` layout.
  Runtime deps: `anthropic`, `python-dotenv`. Dev deps: `pytest`, `vcrpy`, `ruff`, `mypy`,
  `pandas`, `matplotlib`, `pytest-cov`. Configure `[tool.ruff]`, `[tool.mypy]` (`strict = true`,
  target `src`), `[tool.pytest.ini_options]` (testpaths). Package name `contextvm`, version `0.1.0`.
- **Test cases:** `uv run python -c "import contextvm"` succeeds; `uv run pytest --version`,
  `uv run ruff --version`, `uv run mypy --version` all print versions.
- **Skills:** —
- **Done when:** package imports; toolchain commands run; lockfile committed; `pyproject.toml`
  matches the stack in `PROJECT.md` §8.

### [x] T0.3 — Package directory skeleton
- **Depends on:** T0.2
- **Files:** `src/contextvm/policies/__init__.py`, `src/contextvm/adapters/__init__.py`,
  `tests/unit/__init__.py`, `tests/integration/__init__.py`, `tests/integration/cassettes/.gitkeep`,
  `evals/datasets/`, `evals/results/v0.1/traces/.gitkeep`, `examples/.gitkeep`
- **Goal:** Empty dir tree matching `PROJECT.md` §10 so later tasks only add files, never folders.
- **Implementation notes:** Create the exact layout from `PROJECT.md` §10. No logic. `__init__.py`
  files empty for now.
- **Test cases:** `uv run pytest` collects 0 tests and exits 0 (no errors); `uv run mypy --strict src`
  passes on the empty package.
- **Skills:** —
- **Done when:** directory tree matches `PROJECT.md` §10; pytest and mypy both green on the skeleton.

### [x] T0.4 — CI workflow files (test + publish)
- **Depends on:** T0.3
- **Files:** `.github/workflows/test.yml`, `.github/workflows/publish.yml`
- **Goal:** Author the CI/CD pipelines described in `AGENTS.md` §7.
- **Implementation notes:** `test.yml` — matrix `os: [ubuntu-latest, macos-latest]`, `python: 3.11`;
  steps: checkout → setup uv → `uv sync` → `ruff check .` → `mypy --strict src` → `pytest tests/unit
  tests/integration`. Eval jobs excluded. `publish.yml` — trigger on tag `v*.*.*`; build sdist+wheel
  with hatchling; publish via PyPI Trusted Publishers (OIDC, no token). See `AGENTS.md` §7 for the
  exact step list.
- **Test cases:** YAML is valid (parses); workflow step list matches `AGENTS.md` §7. (CI executes on
  push — local verification is structural only.)
- **Skills:** `review`
- **Done when:** both workflow files exist, are valid YAML, and encode the gates in `AGENTS.md` §7;
  no secrets committed.

### [x] T0.5 — Phase 0 architecture-review checkpoint
- **Depends on:** T0.1, T0.2, T0.3, T0.4
- **Files:** — (review only)
- **Goal:** Confirm the foundation is clean before any library code lands.
- **Implementation notes:** Verify layout, tooling config, and CI match `PROJECT.md` §8/§10 and
  `AGENTS.md` §7. Fix any drift now while it's cheap.
- **Test cases:** full `ruff` + `mypy --strict` + `pytest` all green on the empty repo.
- **Skills:** `improve-codebase-architecture`, `verify`
- **Done when:** checkpoint review done, no findings open; flip Phase 0 to `[x]`.

---

## Phase 1 — Core domain

Goal: the pure, network-free data layer — messages, token counting, the store.

### [x] T1.1 — `Message` dataclass
- **Depends on:** T0.5
- **Files:** `src/contextvm/message.py`, `tests/unit/test_message.py`
- **Goal:** The immutable-ish unit of conversation with the metadata policies need.
- **Implementation notes:** Fields per `PROJECT.md` §11.1: `role` (literal `system|user|assistant|tool`),
  `content: str`, `tokens: int | None`, `pinned: bool = False`, `created_turn: int`,
  `metadata: dict[str, Any]` (default empty). Use `@dataclass`. Make illegal states hard: role is a
  `Literal`, not free str. Provide a `to_anthropic_dict()` (role/content) helper or keep that in store
  per design — decide and document in the docstring-free way (one WHY comment if non-obvious).
- **Test cases:** construct each role; default `pinned=False` and empty metadata; invalid role rejected
  by the type checker (and a runtime guard if you add one — test it); equality/repr behaves.
- **Skills:** `tdd`
- **Done when:** Message constructs for all roles, types are strict-clean, tests green.

### [x] T1.2 — Token counter + calibration test
- **Depends on:** T1.1
- **Files:** `src/contextvm/tokens.py`, `tests/unit/test_tokens.py`
- **Goal:** Fast, free, local token counting calibrated against the API (`PROJECT.md` D8).
- **Implementation notes:** `count(message_or_text) -> int` using a local approximation
  (`anthropic.tokenize` if available, else a tiktoken-style approximation). Separate, **API-using**
  calibration test that compares local count to `messages.count_tokens` on a fixed corpus and asserts
  ≤2% mean error — this test **skips when `ANTHROPIC_API_KEY` is unset** (so CI stays free).
- **Test cases:** counts are positive ints; empty string → 0; monotonic (longer text ≥ shorter);
  deterministic (same input twice = same count); calibration test present and `pytest.mark.skip`-guarded
  on missing key.
- **Skills:** `tdd`
- **Done when:** local counts deterministic and tested; calibration test exists and skips without a key.

### [x] T1.3 — `MessageStore`
> **Deviation (deferred):** the `policy` reference (§6 `MessageStore(policy=...)`) is NOT
> added here — its type `EvictionPolicy` is built in T2.1 and its consumer (the adapter) in
> Phase 3. Adding it now would import an unbuilt module (breaks `mypy --strict`) and violate
> the dep-ordering rule. Wire `policy` in Phase 2 once the ABC exists. See `learning/T1.3-store.md`.
>
> **Post-review hardening (after T1.4):** a two-agent review pass led to three fixes —
> (1) `created_turn` is now a real per-turn counter (was a per-message index); (2) `pin`/`unpin`
> reject out-of-range *and negative* indices (fail loud); (3) the `messages` property deep-copies
> so external code can't mutate stored `Message` objects (`add()` still returns a live handle for
> attaching metadata). Coverage stayed at 100%. See `learning/T1.5-review-hardening.md`.
- **Depends on:** T1.1, T1.2
- **Files:** `src/contextvm/store.py`, `tests/unit/test_store.py`
- **Goal:** Holds all messages; supports pin/unpin; renders the Anthropic payload.
- **Implementation notes:** API per `PROJECT.md` §11.3: `add_system/add_user/add_assistant/add_tool`
  (or a general `add` + helpers), `pin(index)`, `unpin(index)`, `messages` property,
  `to_anthropic_payload()` (system separated from the messages list per Anthropic's API shape).
  Auto-assign `created_turn`. Populate `tokens` via `tokens.count`. Store *holds* a policy reference
  but does not call it (the adapter drives `fit`); confirm against `PROJECT.md` §5.
- **Test cases:** add messages → correct order and `created_turn`; pin/unpin toggles the flag;
  `to_anthropic_payload` separates system correctly and preserves order; tokens populated on add;
  empty store renders empty payload.
- **Skills:** `tdd`
- **Done when:** store behavior fully covered; ≥85% coverage on `store.py`; strict-clean; green.

### [x] T1.4 — Phase 1 architecture-review checkpoint
- **Depends on:** T1.1, T1.2, T1.3
- **Files:** — (review only)
- **Goal:** Ensure the core domain is cleanly separated (pure, no network leakage) before policies.
- **Implementation notes:** Verify scoring/store/token responsibilities don't bleed; seams are clean.
- **Test cases:** full suite green; coverage report checked.
- **Skills:** `improve-codebase-architecture`, `verify`
- **Done when:** no findings open; flip Phase 1 to `[x]`.

---

## Phase 2 — Policies & errors

Goal: the eviction framework — the actual contribution.

### [x] T2.1 — `EvictionPolicy` ABC
- **Depends on:** T1.4
- **Files:** `src/contextvm/policies/base.py`, `tests/unit/test_policy_base.py`
- **Goal:** The contract every policy honors (LSP, `PROJECT.md` §5/§11.4).
- **Implementation notes:** `class EvictionPolicy(ABC)` with abstract
  `fit(self, messages: list[Message], budget: int) -> list[Message]`. Contract documented (one WHY
  comment): pinned always kept; output total tokens ≤ budget or raises `BudgetExceededError`; original
  order preserved among kept messages.
- **Carryover from T1.3:** once `EvictionPolicy` exists here, add the deferred
  `policy: EvictionPolicy` field to `MessageStore.__init__` (the §6 `MessageStore(policy=...)`
  surface) — it was postponed in T1.3 because the type didn't exist yet.
- **Test cases:** ABC cannot be instantiated; a trivial concrete subclass satisfies the signature and
  is type-checkable.
- **Skills:** `tdd`, `design-an-interface`
- **Done when:** ABC defined, contract documented, subclassing verified, strict-clean.

### [x] T2.2 — `BudgetExceededError`
- **Depends on:** T2.1
- **Files:** `src/contextvm/errors.py`, `tests/unit/test_errors.py`
- **Goal:** Loud failure when pinned messages alone exceed the budget (`PROJECT.md` D7).
- **Implementation notes:** Custom exception subclass; carries the pinned-token total and budget in the
  message for debuggability.
- **Test cases:** raised with informative message; is an `Exception` subclass; attributes accessible.
- **Skills:** `tdd`
- **Done when:** error type exists and is tested; will be wired by T2.3/T2.4.

### [x] T2.3 — `NaiveTruncation` policy (the baseline)
- **Depends on:** T2.1, T2.2
- **Files:** `src/contextvm/policies/truncation.py`, `tests/unit/test_truncation.py`
- **Goal:** Drop oldest non-pinned until the budget fits — the deliberate punching bag.
- **Implementation notes:** Keep all pinned; among non-pinned, drop oldest first until total ≤ budget.
  If pinned alone > budget → `BudgetExceededError`. No-op when everything already fits. Preserve order.
- **Test cases:** everything fits → returns all (no-op); over budget → drops oldest non-pinned first;
  pinned never dropped; pinned-overflow → `BudgetExceededError`; empty store → empty list; order preserved.
- **Skills:** `tdd`
- **Done when:** all cases green; ≥85% coverage on the file; strict-clean.

### [x] T2.4 — `ImportanceScored` policy (the contribution)
- **Depends on:** T2.1, T2.2
- **Files:** `src/contextvm/policies/importance.py`, `tests/unit/test_importance.py`
- **Goal:** Composite-score messages, keep highest, drop lowest until budget fits (`PROJECT.md` D2).
- **Implementation notes:** Formula (`PROJECT.md` §7 D2):
  `score = w_role·role_weight(role) + w_recency·exp(-λ·age_turns) + w_pinned·(∞ if pinned else 0)`.
  Defaults `w_role=0.4, w_recency=0.4, w_pinned=0.2, λ=0.05`; role weights
  `system=1.0, user=0.7, tool=0.6, assistant=0.5`. The scoring function must be **pure** (no I/O) so it
  unit-tests without the network. `age_turns` relative to the latest turn. Greedily drop lowest score
  until total ≤ budget; pinned (∞) never drop; pinned-overflow → `BudgetExceededError`.
  **Note (from Phase 1 review):** `created_turn` is a real per-turn counter set by the store —
  a turn = one user message + the assistant/tool responses to it; system setup before the first
  user message is turn 0. So `age_turns = latest.created_turn - msg.created_turn` is measured in
  conversational turns (not message index); the λ defaults assume this turn axis.
- **Test cases:** pure scoring returns expected ordering for a crafted sequence; pinned scored as
  effectively infinite and never dropped; higher λ drops old messages sooner (monotonic in λ); ties
  resolved deterministically (define + test the tiebreak, e.g. older loses); everything fits → no-op;
  pinned-overflow → `BudgetExceededError`; empty store → empty list; weights are configurable and change
  outcomes as expected.
- **Skills:** `tdd`, `review`
- **Done when:** formula behavior fully covered incl. edge cases; ≥85% coverage; strict-clean; reviewed.

### [x] T2.5 — Phase 2 architecture-review checkpoint
- **Depends on:** T2.1, T2.2, T2.3, T2.4
- **Files:** — (review only)
- **Goal:** Confirm both policies are substitutable (LSP) and share no duplicated budget logic (DRY).
- **Implementation notes:** If truncation and importance duplicate "fits within budget" logic, factor a
  shared pure helper — but only if it's genuinely shared (no premature abstraction).
- **Test cases:** full suite green; both policies pass the same contract tests.
- **Skills:** `improve-codebase-architecture`, `verify`
- **Done when:** no findings open; flip Phase 2 to `[x]`.

---

## Phase 3 — Adapter & integration

Goal: connect to Anthropic; prove the end-to-end loop with recorded responses; finalize public API.

### [ ] T3.1 — `AnthropicChat` adapter
- **Depends on:** T2.5
- **Files:** `src/contextvm/adapters/anthropic.py`, `tests/unit/test_adapter_unit.py`
- **Goal:** The glue: evict-before-send, send, append response (`PROJECT.md` §5, D6).
- **Implementation notes:** `AnthropicChat(store, model)`. `send(text)`: append user msg → call
  `policy.fit(store.messages, budget)` → `client.messages.create(...)` (support streaming and
  non-streaming) → append assistant response with tokens from the API usage block (D6: eviction before
  send; streamed response appended on completion). Adapter must depend on the `EvictionPolicy`
  abstraction, not a concrete policy.
- **Test cases (unit, no network — mock/stub the client):** `send` appends user then assistant in order;
  `fit` is invoked before the API call; streaming vs non-streaming both append correctly; token count from
  usage is recorded.
- **Skills:** `tdd`
- **Done when:** adapter logic unit-tested with a stubbed client; strict-clean; green.

### [ ] T3.2 — VCR integration test
- **Depends on:** T3.1
- **Files:** `tests/integration/test_anthropic_chat.py`, `tests/integration/cassettes/*.yaml`
- **Goal:** Real end-to-end against a *recorded* 20-turn conversation — no live billing in CI.
- **Implementation notes:** Use VCR.py; record once with a real key, commit the cassette, replay forever.
  Scrub the API key from the cassette. Demonstrate eviction firing within the recorded convo at
  `budget_tokens` tight enough to trigger it.
- **Test cases:** replayed convo runs without a live key; eviction fires at least once; assistant
  responses are appended; no API key present in committed cassette.
- **Skills:** `tdd`, `qa`
- **Done when:** integration test passes from the cassette with `ANTHROPIC_API_KEY` unset; key scrubbed.

### [ ] T3.3 — Public API re-exports
- **Depends on:** T3.1
- **Files:** `src/contextvm/__init__.py`, `src/contextvm/adapters/__init__.py`,
  `tests/unit/test_public_api.py`
- **Goal:** Freeze the 8-name public surface (`PROJECT.md` §6).
- **Implementation notes:** `from contextvm import MessageStore, Message, NaiveTruncation,
  ImportanceScored, BudgetExceededError`; `from contextvm.adapters import AnthropicChat`. Define
  `__all__`. Nothing else public.
- **Test cases:** each of the 8 names imports from its documented path; `__all__` matches; importing an
  internal-only symbol from the top level is not part of the public contract.
- **Skills:** `tdd`, `review`
- **Done when:** public surface matches `PROJECT.md` §6 exactly; import tests green; strict-clean.

### [ ] T3.4 — Phase 3 architecture-review checkpoint
- **Depends on:** T3.1, T3.2, T3.3
- **Files:** — (review only)
- **Goal:** Confirm the library is usable in the "5 lines" from `PROJECT.md` §6 and the network lives
  only at the adapter edge.
- **Test cases:** the §6 example runs (against a stub/cassette); full suite green.
- **Skills:** `improve-codebase-architecture`, `verify`
- **Done when:** no findings open; flip Phase 3 to `[x]`. **Library MVP complete.**

---

## Phase 4 — Eval harness (the differentiator)

Goal: the scored, reproducible benchmark that makes this portfolio-grade. Respect the $30 cap.

### [ ] T4.1 — Budget guard
- **Depends on:** T3.4
- **Files:** `evals/budget.py`, `tests/unit/test_budget.py`
- **Goal:** Track $ spent; hard-stop at 90% of `CONTEXTVM_BUDGET_USD` (`PROJECT.md` §13).
- **Implementation notes:** Accumulate cost from API usage; raise/stop at the threshold; print projected
  cost before a run; require explicit confirmation to spend >$5 in one invocation.
- **Test cases:** accumulation correct; hard-stop fires at the threshold; projection printed; >$5 run
  gated. (All testable without real API by feeding usage numbers.)
- **Skills:** `tdd`, `qa`
- **Done when:** guard logic fully tested deterministically; strict-clean.

### [ ] T4.2 — LoCoMo loader (dev subset)
- **Depends on:** T4.1
- **Files:** `evals/datasets/locomo.py`, `tests/unit/test_locomo_loader.py`
- **Goal:** Load LoCoMo conversations + recall questions; expose a 3-convo dev subset.
- **Implementation notes:** Download from HuggingFace (verify exact dataset ID at build time per
  `PROJECT.md` §12.1/§20). Normalize into `(messages, question, ground_truth)` records. Dev subset = 3
  convos; full = 10.
- **Test cases:** loader parses into the normalized shape; dev subset returns exactly 3; records carry
  question + ground truth. (Use a tiny committed fixture so the test needs no network.)
- **Skills:** `tdd`
- **Done when:** loader returns normalized records; subset works; tested against a fixture offline.

### [ ] T4.3 — Synthetic dataset generator
- **Depends on:** T4.1
- **Files:** `evals/datasets/synthetic.py`, `tests/unit/test_synthetic.py`
- **Goal:** Generate planted-fact conversations parameterized by difficulty (`PROJECT.md` §12.1).
- **Implementation notes:** Params `(num_turns, fact_distance, distractor_density)`. Plant a fact at turn
  N, ask for recall at N+M. **Seeded RNG** for determinism. Same normalized record shape as LoCoMo.
- **Test cases:** fixed seed → identical output across runs; fact is present and recoverable at the asked
  turn; distractor density scales distractor count; recall distance M honored.
- **Skills:** `tdd`
- **Done when:** generator deterministic under seed; shape matches loader contract; tested.

### [ ] T4.4 — Eval runner
- **Depends on:** T4.2, T4.3
- **Files:** `evals/policies_under_test.py`, `evals/run.py`, `tests/unit/test_eval_runner.py`
- **Goal:** Run policy×dataset matrix; grade with Haiku-as-judge; emit metrics + traces (`PROJECT.md` §12).
- **Implementation notes:** Baselines = Unlimited / NaiveTruncation / ImportanceScored. For each record:
  run the convo through each policy, ask the question, capture the answer. Grade with Haiku-as-judge
  (yes/no vs ground truth). Metrics: task accuracy (bootstrap 95% CI over convos), effective tokens/turn,
  $/task, eviction events. Write raw JSONL traces to `evals/results/v0.1/traces/`. Respect T4.1 budget
  guard. Default `budget_tokens=20_000`.
- **Test cases (offline):** matrix assembles all 3 baselines × dataset; bootstrap CI computed correctly on
  synthetic scores; trace writer emits valid JSONL; grader prompt/parse handles yes/no robustly (stub the
  judge). Live grading is run manually, not in CI.
- **Skills:** `tdd`, `qa`, `review`
- **Done when:** runner orchestrates the matrix and writes auditable traces; logic unit-tested offline.

### [ ] T4.5 — λ-decay ablation
- **Depends on:** T4.4
- **Files:** `evals/ablation_lambda.py`
- **Goal:** Sweep λ∈{0.02,0.05,0.10} on 5 synthetic convos (Haiku, ~$1) and pick the winner.
- **Implementation notes:** Fix dataset + policy, vary λ, record accuracy. Cheap (`PROJECT.md` §12.4).
- **Test cases:** ablation assembles 3 λ runs and a comparable accuracy table (stubbed judge for the unit
  check). Real sweep run manually on Haiku.
- **Skills:** `qa`
- **Done when:** ablation script produces an accuracy-vs-λ table; ready for the canonical Haiku run.

### [ ] T4.6 — Results writer + canonical run artifacts
- **Depends on:** T4.4, T4.5
- **Files:** `evals/results/v0.1/numbers.md`, `evals/results/v0.1/plot.png`,
  `evals/README.md`, `evals/results/v0.1/traces/` (populated)
- **Goal:** Produce the numbers table, the plot, and reproducibility docs (`PROJECT.md` §12.5).
- **Implementation notes:** Dev iterate on Haiku (3 LoCoMo + 20 synthetic). Canonical run on Sonnet
  **once** (10 LoCoMo + 20 synthetic × 3 baselines). Plot: accuracy vs eviction-pressure, 3 baselines
  overlaid. `evals/README.md`: full methodology + re-run instructions. **Watch the budget guard.**
- **Test cases:** numbers.md has all 3 baselines with bootstrap CIs; plot generated; traces committed;
  re-run instructions present. (This task is largely a measured run, governed by §13 budget.)
- **Skills:** `qa`
- **Done when:** numbers + plot + traces + methodology published and reproducible; spend ≤ cap.

### [ ] T4.7 — Phase 4 architecture-review checkpoint
- **Depends on:** T4.1–T4.6
- **Files:** — (review only)
- **Goal:** Confirm the eval is reproducible, auditable, and honest before it goes in the README.
- **Test cases:** offline eval unit tests green; a dev re-run reproduces published dev numbers within CI bounds.
- **Skills:** `improve-codebase-architecture`, `verify`, `qa`
- **Done when:** no findings open; flip Phase 4 to `[x]`.

---

## Phase 5 — Docs & demo

Goal: the public-facing story, backed by the numbers from Phase 4.

### [ ] T5.1 — README
- **Depends on:** T4.7
- **Files:** `README.md`
- **Goal:** Thesis, install, 5-line example, **numbers table**, MemGPT comparison, methodology link.
- **Implementation notes:** Use the thesis from `PROJECT.md` §2, the §6 example, the real numbers from
  T4.6, the prior-art table from `PROJECT.md` §3. The numbers table vs NaiveTruncation + Unlimited is the
  centerpiece (`PROJECT.md` §15 Docs checklist).
- **Test cases:** the 5-line example in the README actually runs (against cassette/stub); all checklist
  items in `PROJECT.md` §15 Docs are present.
- **Skills:** `edit-article`, `review`
- **Done when:** README complete, example verified, links resolve.

### [ ] T5.2 — ROADMAP, CHANGELOG, LICENSE
- **Depends on:** T4.7
- **Files:** `ROADMAP.md`, `CHANGELOG.md`, `LICENSE`
- **Goal:** v0.2+ commitments, v0.1 changelog, MIT license.
- **Implementation notes:** ROADMAP from `PROJECT.md` §19 (incl. the v0.2 compression note — this is
  what `/compact` does, deferred for cost/nondeterminism). CHANGELOG v0.1 Added section. LICENSE = MIT.
- **Test cases:** all three files present and well-formed; ROADMAP matches §19; LICENSE is valid MIT.
- **Skills:** —
- **Done when:** files complete and consistent with the spec.

### [ ] T5.3 — Demo notebook
- **Depends on:** T5.1
- **Files:** `examples/demo.ipynb`
- **Goal:** End-to-end runnable notebook featuring the failure case (truncation loses a fact,
  ImportanceScored saves it).
- **Implementation notes:** `PROJECT.md` §15 — the real failure case is the hook. Keep it runnable from a
  clean install (cassette or small live budget).
- **Test cases:** notebook runs top-to-bottom without error; the failure case is visible (truncation drops
  the planted fact; importance retains it).
- **Skills:** `qa`
- **Done when:** notebook runs clean and demonstrates the contrast.

### [ ] T5.4 — Phase 5 review checkpoint
- **Depends on:** T5.1, T5.2, T5.3
- **Files:** — (review only)
- **Goal:** Docs are accurate, claims match the published numbers, nothing overstated.
- **Test cases:** every number in the README traces to `evals/results/v0.1/`.
- **Skills:** `review`, `verify`
- **Done when:** no findings open; flip Phase 5 to `[x]`.

---

## Phase 6 — Release & launch

Goal: ship v0.1.0 and tell the story.

### [ ] T6.1 — Ship-checklist pass
- **Depends on:** T5.4
- **Files:** — (verification against `PROJECT.md` §15)
- **Goal:** Every box in `PROJECT.md` §15 ticked.
- **Implementation notes:** Clean-venv install check, CI green on both OS, public-import check, coverage
  ≥85%, mypy/ruff clean, all docs present.
- **Test cases:** each §15 item verified and recorded.
- **Skills:** `verify`, `qa`
- **Done when:** all §15 boxes ticked.

### [ ] T6.2 — Final architecture review
- **Depends on:** T6.1
- **Files:** — (review only)
- **Goal:** Whole-codebase modularity/quality pass before tagging.
- **Test cases:** full suite green; no architectural findings open.
- **Skills:** `improve-codebase-architecture`, `code-review`
- **Done when:** clean bill of health.

### [ ] T6.3 — Tag & publish
- **Depends on:** T6.2
- **Files:** `pyproject.toml` (version), `CHANGELOG.md`
- **Goal:** Release `0.1.0` to PyPI via the `publish.yml` workflow.
- **Implementation notes:** Confirm version `0.1.0`, finalize CHANGELOG, tag `v0.1.0`. **Tagging/pushing
  is a release action — confirm with the user before pushing the tag.** Publish runs via Trusted Publishers.
- **Test cases:** `pip install contextvm` works in a clean Python 3.11 venv post-publish.
- **Skills:** `verify`
- **Done when:** package live on PyPI; clean-venv install verified.

### [ ] T6.4 — Launch assets (described)
- **Depends on:** T6.3
- **Files:** launch drafts (location per user preference)
- **Goal:** 90-second demo video (failure case), Show HN draft, social posts (`PROJECT.md` §16).
- **Implementation notes:** Lead with the $30 eval cost + numbers table. Video features the real failure
  case. **Posting publicly is a user action — draft only; do not post without explicit approval.**
- **Test cases:** N/A (assets).
- **Done when:** drafts ready for the user to publish; flip Phase 6 to `[x]`. **v0.1 shipped.**
```
