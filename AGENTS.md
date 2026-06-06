# AGENTS.md — ContextVM Engineering Handbook

> **This is the read-first document for every session/agent working on ContextVM.**
> It defines *how* we build. `PROJECT.md` defines *what* we build. `EXECUTION_PLAN.md`
> tracks *which task is next* and *what is done*.
>
> If you read nothing else, read §0.

---

## §0 — How to use this repo (agent protocol)

You are one of many sessions that will touch this project over its lifetime. You have no
memory of previous sessions. This handbook + the task tracker are how we stay coherent.

**Read order, every session, before writing anything:**

1. `AGENTS.md` (this file) — the rules of engagement.
2. `PROJECT.md` §4 (MVP scope, LOCKED) — what is in and out. Do not exceed it.
3. `EXECUTION_PLAN.md` — the task list and current state.

**How to pick work:**

- Find the **lowest-numbered task that is `[ ]` (todo) and whose every dependency is `[x]` (done)**.
- That is your task. Do not skip ahead. Do not batch multiple tasks into one change.
- **One task = one focused, reviewable change.** This is non-negotiable. It keeps diffs small,
  reviews honest, and the history bisectable.

**How to execute a task:**

1. Set its checkbox to `[~]` (in progress) in `EXECUTION_PLAN.md` before you start.
2. Confirm its **Definition of Ready** (§4) is met. If not, the task is blocked — mark `[!]`,
   note why, and stop.
3. Follow the lifecycle in §3 (test-first). Use the skills listed on the task (§8).
4. When the task's **Definition of Done** (§4) is fully satisfied, set the checkbox to `[x]`
   and draft the Conventional Commit message (§5). Do not flip to `[x]` on partial work.

**Hard rules:**

- Never start a task whose dependencies are not all `[x]`.
- Never silently expand scope beyond `PROJECT.md` §4. If you think scope must change, stop and
  surface it to the user — do not just do it.
- Never mark a task done with red tests, dirty `ruff`, or dirty `mypy --strict`.
- The eval suite (Phase 4) is the project's reason to exist. Cut features before you cut the eval.

---

## §1 — Project context

ContextVM is a small, framework-agnostic Python library that treats an LLM's context window
like an OS treats RAM: when the window fills, it applies a **pluggable eviction policy**
(recency-decayed, role-weighted, importance-scored, with pinned regions that can never be
evicted) instead of crashing or naively dropping the oldest messages. It ships with measured
benchmarks against naive truncation on the LoCoMo long-conversation memory benchmark.

- **Full spec (the PRD):** `PROJECT.md` — architecture, API, design decisions (D1–D8), eval
  strategy, budget, sprint plan, interview prep. This is the source of truth for *what* to build.
- **Plain-language explainer:** `UNDERSTAND_THIS.md` — the ELI5 version of the problem, the
  solution, and the eval. Read it if any concept here is unclear.

**The three locked constraints — every decision must respect these:**

1. **≤ $30 total API spend.** Iterate on Haiku; run Sonnet last and once. See `PROJECT.md` §13.
2. **MVP scope is frozen** (`PROJECT.md` §4). Compression, multi-provider, semantic scoring,
   extra policies are all explicitly *out* of v0.1.
3. **The eval is the deliverable.** Code without numbers is just another memory library. The
   three-baseline scored table (Unlimited / NaiveTruncation / ImportanceScored) is what makes
   this portfolio-grade.

---

## §2 — Engineering principles (the A–Z)

These are the standards a mature org holds. Each is stated as **principle — why it matters —
how it applies to ContextVM**. Internalize them; they are the bar every task is reviewed against.

- **Single Responsibility (the S in SOLID)** — *A module should have one reason to change.* —
  `tokens.py` only counts tokens; `store.py` only holds messages; a policy only decides what to
  keep. A policy must never call the network; the adapter must never score messages.

- **Open/Closed** — *Open for extension, closed for modification.* — New eviction strategies are
  added by subclassing `EvictionPolicy`, never by editing existing policies. This is the entire
  point of the policy framework.

- **Liskov Substitution** — *Subtypes must be usable wherever the base type is.* — Every
  `EvictionPolicy` honors the same `fit(messages, budget) -> list[Message]` contract: pinned
  messages always survive, output never exceeds budget (or raises `BudgetExceededError`). The
  eval harness swaps policies blindly and must not care which one it got.

- **Interface Segregation** — *Don't force clients to depend on methods they don't use.* — The
  public surface is 8 names (`PROJECT.md` §6). Everything else is internal. Small surface =
  fewer ways to misuse, fewer questions you can't answer.

- **Dependency Inversion** — *Depend on abstractions, not concretions.* — `AnthropicChat` depends
  on the `EvictionPolicy` abstraction, not on `ImportanceScored` specifically. `MessageStore`
  holds a policy by interface.

- **DRY (Don't Repeat Yourself)** — *Every piece of knowledge has one authoritative home.* — The
  importance formula lives in exactly one place. Role weights are one constant. Test fixtures for
  message sequences are shared, not copy-pasted per test.

- **KISS (Keep It Simple)** — *The simplest thing that works wins.* — No clever metaclasses, no
  plugin registries, no config DSL. A policy is a class with one method.

- **YAGNI (You Aren't Gonna Need It)** — *Don't build for hypothetical futures.* — No compression
  hooks, no multi-provider abstraction beyond what one adapter needs, no embedding plumbing.
  Those are roadmap items with their own evals. Three similar lines beat one premature abstraction.

- **Composition over inheritance** — *Prefer assembling small parts over deep class trees.* — The
  one inheritance we use (`EvictionPolicy` ABC → concrete policies) is shallow and deliberate.
  Everything else composes: store *has a* policy, adapter *has a* store.

- **Deep modularity** — *Small, pure functions with single responsibility and clear seams.* — The
  scoring function is pure: same messages in, same scores out, no I/O. This is what makes it unit-
  testable without the network and reasoned about in isolation. Keep the network at the edges.

- **Type everything (`mypy --strict`)** — *Types are machine-checked documentation.* — Every
  public function has full annotations. No `Any` in the public surface. This is a direct hiring
  signal and it catches whole classes of bugs before tests run.

- **Fail loud at boundaries** — *Surface bad state immediately where it enters.* — If pinned
  messages exceed the budget, raise `BudgetExceededError` at `fit()` time. Don't silently drop a
  pinned message; that's a bug in the caller's code and they must hear about it. Trust internal
  code; validate at the system edge (user input, API responses).

- **Make illegal states unrepresentable** — *Design types so bad combinations can't be built.* —
  A `Message` always carries its role, content, and pinned flag together. There is no "half-built"
  message. Prefer enums/literals for role over free strings where practical.

- **No dead code, no premature abstraction** — *Delete what you don't use; abstract only on the
  third repetition.* — If a helper has one caller, inline it. If an interface has one
  implementation and no second on the roadmap-for-this-version, it's premature.

- **Small, reviewable diffs** — *A diff a human can fully understand in one sitting.* — This is why
  one task = one change. A reviewer (or future you) can hold the whole change in their head.

- **Conventional Commits** — *Machine-readable, scannable history.* — `feat:`, `fix:`, `test:`,
  `docs:`, `chore:`, `refactor:`. See §5. The history should read like a changelog.

- **Test-Driven Development (red → green → refactor)** — *Write the failing test first.* — It
  forces you to design the interface from the caller's view, proves the test can fail, and gives
  you a safety net to refactor under. Every implementation task in `EXECUTION_PLAN.md` lists its
  required test cases *before* the code exists. See §3 and §6.

---

## §3 — The lifecycle (process flow)

Every task flows through this pipeline. It mirrors how a real org gates work from idea to
production: design review → ready → implement under test → code review → CI → merge.

```
  ┌─────────────┐
  │  INCEPTION  │  PROJECT.md — what & why (already done; frozen spec)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │   DESIGN    │  Agree the interface (signatures, types) + record any non-obvious
  │             │  decision. Most design is pre-made in PROJECT.md §6/§7 (D1–D8).
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │    READY    │  Definition of Ready met? (deps [x], interface clear, test cases listed)
  │   (DoR)     │  If no → mark [!] blocked, stop.
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │   RED       │  Write the failing test(s) FIRST. Run them. Watch them fail for the
  │             │  right reason. (invoke `tdd`)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │   GREEN     │  Write the minimum code to pass. No extra features (YAGNI).
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │  REFACTOR   │  Clean up under green tests. (invoke `simplify` if the diff grew)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │ SELF-REVIEW │  Diff review against §2 + §5 checklist. (invoke `review` / `code-review`)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │  CI GATES   │  ruff clean · mypy --strict clean · pytest green (locally = what CI runs)
  │             │  (invoke `verify`)
  └──────┬──────┘
         ▼
  ┌─────────────┐
  │ MERGE/DONE  │  Flip checkbox to [x]. Draft Conventional Commit. Move to next task.
  └─────────────┘
```

At the **end of each phase** there is an explicit architecture-review checkpoint task — run
`improve-codebase-architecture` to catch modularity rot before the next phase builds on top.

---

## §4 — Definition of Ready / Definition of Done

**Definition of Ready (DoR)** — a task may only move to `[~]` when *all* are true:

- [ ] Every dependency task is `[x]`.
- [ ] The interface (function/class signatures, types) is clear from `PROJECT.md` or the task notes.
- [ ] The task's test cases are enumerated (they are, in `EXECUTION_PLAN.md`).
- [ ] The task fits within `PROJECT.md` §4 scope.

**Definition of Done (DoD)** — global gate; a task may only move to `[x]` when *all* are true:

- [ ] Test cases listed on the task are written and **green**.
- [ ] `ruff check` is clean.
- [ ] `mypy --strict` is clean.
- [ ] Public API (if any added) is fully typed and re-exported per `PROJECT.md` §6.
- [ ] No dead code, no commented-out code, no TODOs left dangling.
- [ ] The task's own "Done when" criteria (in `EXECUTION_PLAN.md`) are met.
- [ ] Checkbox flipped to `[x]` and a Conventional Commit message drafted.

> "Done" means *done* — green, clean, typed, reviewed. A green test on dirty types is not done.

---

## §5 — Version control & code review

**Branch naming** (when git is initialized in Phase 0):

- `feat/<short-slug>` — new functionality (e.g. `feat/importance-policy`)
- `fix/<short-slug>` — bug fix
- `test/<short-slug>` — tests only
- `chore/<short-slug>` — tooling, config, deps
- `docs/<short-slug>` — documentation
- `refactor/<short-slug>` — behavior-preserving cleanup

**Conventional Commits** — `type(scope): summary` in imperative mood. Examples:

```
feat(policies): add ImportanceScored composite eviction policy
test(store): cover pin/unpin and to_anthropic_payload ordering
fix(tokens): correct off-by-one in calibration tolerance check
chore(ci): add ruff + mypy + pytest matrix workflow
docs(readme): add numbers table and MemGPT comparison
refactor(adapter): extract streaming response assembly
```

Keep the subject ≤ ~70 chars. Body explains *why*, not *what* (the diff shows what).

**Self-review checklist** (run before flipping a task to `[x]`; this is the "PR review" gate):

- [ ] Does the diff do exactly one thing (the task), nothing more?
- [ ] Is every new public symbol typed and intentional?
- [ ] Are illegal states unrepresentable, and are boundaries failing loud?
- [ ] Did I add a test for each behavior, including the edge cases the task lists?
- [ ] Could a teammate understand this diff cold? Are the only comments explaining *why*?
- [ ] No scope creep, no dead code, no premature abstraction?

For substantive logic (policies, adapter, eval runner), invoke the `review` or `code-review`
skill on the diff before marking done.

---

## §6 — Testing strategy (the test pyramid)

ContextVM has three test layers. Most tests live at the bottom (fast, free, deterministic).

```
        /\
       /  \      EVAL  — the scored suite (Phase 4). Not pass/fail; outputs numbers.
      /----\            Costs API $. Run on Haiku in dev, Sonnet once for canonical.
     /      \    INTEGRATION — adapter against recorded API responses (VCR.py cassettes).
    /--------\               No live billing in CI. ~one cassette-driven test file.
   /          \  UNIT — the bulk. Pure functions, no network. Milliseconds. Free.
  /____________\        Message, store, tokens, every policy, error paths, edge cases.
```

- **Unit (`tests/unit/`)** — no API calls, fully deterministic, the majority of tests. Covers
  `message.py`, `store.py`, `tokens.py` (logic), and every policy including ties, empty store,
  and all-pinned overflow. **Coverage target: ≥85% on `policies/` and `store.py`.**
- **Integration (`tests/integration/`)** — `AnthropicChat` driven by **VCR.py cassettes**
  (committed under `cassettes/`). Records real API responses *once*, replays them forever, so CI
  never bills. Re-record only when the adapter contract changes.
- **Eval (`evals/`)** — the resume-grade contribution. A test suite whose output is a *score*
  (e.g. 24/30), not a checkmark. Three baselines, Haiku-as-judge grading, bootstrap 95% CIs,
  published raw traces. Governed by the $ budget guard (`evals/budget.py`).

**Determinism rules:**

- Synthetic dataset uses a **pinned random seed**.
- The token counter is locally approximated but **calibration-tested** to within 2% mean error
  of `messages.count_tokens` (the calibration test skips when no API key is present).
- Eval runs publish raw JSONL traces so any result is auditable and reproducible.

---

## §7 — CI/CD design (described here; YAML authored in Phase 0)

This section *describes* the pipeline so reviewers understand the intended gates. The actual
workflow files are created in Phase-0 tasks — **not** in the documentation session.

**`.github/workflows/test.yml` — runs on every push & PR:**

```
trigger: push, pull_request
matrix:  os = [ubuntu-latest, macos-latest]   # macos-latest = Apple Silicon
         python = [3.11]
steps:
  1. checkout
  2. install uv
  3. uv sync (install deps from lockfile)
  4. uv run ruff check .          # lint gate
  5. uv run mypy --strict src     # type gate
  6. uv run pytest tests/unit tests/integration   # test gate (no live API; VCR replays)
```

Eval jobs are **not** in CI — they cost money and are run deliberately, locally, by a human.

**`.github/workflows/publish.yml` — runs on tag `v*`:**

```
trigger: push tags 'v*.*.*'
steps:
  1. checkout
  2. build sdist + wheel (hatchling)
  3. publish to PyPI via Trusted Publishers (OIDC, no API token in repo)
```

**Merge gate:** branch protection requires `test.yml` green on both OS targets before merge.
That is the automated equivalent of "two approvals + green build" at a big company.

---

## §8 — Skill-usage map

Invoke these available skills at the right moments. `trigger → skill → expected output`.

| Trigger | Skill | Expected output |
|---|---|---|
| Starting any implementation task | `tdd` | Failing tests written first, then minimal passing code |
| Diff has grown / feels tangled | `simplify` | A smaller, clearer diff with the same behavior |
| Before flipping a logic-bearing task to `[x]` | `review` or `code-review` | Reviewed diff, issues fixed |
| Pre-merge sanity (lint + types + tests) | `verify` | Confirmation all gates are green |
| A test fails or a bug appears | `diagnose` | Root cause identified and fixed (not bypassed) |
| Eval / verification-heavy tasks (Phase 4) | `qa` | Test plan executed, results characterized |
| End of every phase (refactor checkpoint) | `improve-codebase-architecture` | Modularity assessed, seams cleaned before next phase |

Rule: skills assist; they never excuse skipping the DoD. If `diagnose` finds a failing check,
fix the root cause — never bypass with `--no-verify` or by deleting the assertion.

---

## §9 — Release management

- **Versioning:** SemVer. This milestone ships `0.1.0`. Breaking changes bump major (reserved
  for `v1.0` per `PROJECT.md` §19).
- **CHANGELOG.md:** every shipped change recorded under the target version, grouped by type
  (Added / Changed / Fixed). Keep it human-readable.
- **Release flow:** finish Phase 5/6 → bump version in `pyproject.toml` → update CHANGELOG →
  tag `v0.1.0` → `publish.yml` builds and publishes to PyPI via Trusted Publishers.
- **Ship checklist:** the authoritative pre-release gate is `PROJECT.md` §15. Every box ticked
  before claiming v0.1 shipped.

---

## §10 — Status legend (for `EXECUTION_PLAN.md`)

| Mark | Meaning |
|---|---|
| `[ ]` | Todo — not started |
| `[~]` | In progress — claimed by the current session |
| `[x]` | Done — DoD fully satisfied |
| `[!]` | Blocked — note the reason inline; do not proceed |

**State-change rules:**

- Flip `[ ] → [~]` *before* starting work, so a parallel session won't double-claim.
- Flip `[~] → [x]` *only* when the global DoD (§4) **and** the task's "Done when" are all met.
- If blocked, flip to `[!]`, write a one-line reason after the title, and stop — don't guess.
- Editing checkboxes is the *only* in-place mutation of `EXECUTION_PLAN.md` you make during a task
  (besides appending a note); do not rewrite the task schema.
```
