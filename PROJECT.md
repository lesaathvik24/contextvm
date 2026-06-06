# ContextVM — Project Spec (v0.1 MVP)

> Owner: Lekhan Saathvik (`lesaathvik24`)
> Status: pre-Day-1, spec frozen
> Target ship date: 14 days from kick-off
> Hard constraints: ≤$30 API spend (excluding Claude Code subscription), Mac M1 Air dev environment
> Goal of this project: portfolio piece for AI/ML/SWE roles in 3–6 months. Must demo in 90 seconds, must withstand interview cross-examination.

---

## Table of contents

1. [Why this exists](#1-why-this-exists)
2. [Thesis](#2-thesis-one-paragraph-for-readme)
3. [Positioning vs. prior art](#3-positioning-vs-prior-art)
4. [MVP-1 scope (LOCKED)](#4-mvp-1-scope-locked)
5. [Architecture overview](#5-architecture-overview)
6. [Core API](#6-core-api-the-user-facing-surface)
7. [Design decisions with rationale](#7-design-decisions-with-rationale)
8. [Tech stack](#8-tech-stack)
9. [Local setup on Mac M1 Air](#9-local-setup-on-mac-m1-air)
10. [File layout](#10-file-layout)
11. [Implementation order](#11-implementation-order)
12. [Eval strategy](#12-eval-strategy)
13. [Budget plan](#13-budget-plan-30-hard-cap)
14. [Sprint plan — 14 days](#14-sprint-plan--14-days-up-to-40-hrsweek)
15. [Ship checklist](#15-ship-checklist)
16. [Distribution & launch](#16-distribution--launch)
17. [Resume positioning](#17-resume-positioning)
18. [Interview prep — 10 questions with answers](#18-interview-prep--10-questions-with-answers)
19. [Roadmap (post-MVP)](#19-roadmap-post-mvp)
20. [References](#20-references)
21. [Glossary](#21-glossary)

---

## 1. Why this exists

Every non-trivial LLM application eventually fills its context window. The current options are bad:

- **Naive truncation**: drop the oldest messages until the new turn fits. Loses information indiscriminately. Used by most production code because it's one line.
- **Single-strategy summarization**: e.g. Claude Code's `/compact`. Lossy, opinionated, no policy choice.
- **Full agent frameworks** (MemGPT/Letta, Mem0): heavyweight; you have to adopt their entire loop and their data model. Too much surgery if you just want better memory in an existing app.

The gap: a **small, framework-agnostic library** that treats the context window like RAM — with pluggable eviction policies, explicit pinning, and measured benchmarks against naive baselines. Drop it into any Anthropic SDK app in 5 lines.

This is a real, frequently-hit problem with no clean library solution. That's the wedge.

## 2. Thesis (one paragraph for README)

> ContextVM treats an LLM's context window the way an OS treats RAM. When the window fills, ContextVM doesn't crash or naively truncate — it applies a pluggable eviction policy (recency-decayed, importance-scored, with pinned regions that can't be evicted). Drop it into any Anthropic SDK app in 5 lines. Benchmarked against naive truncation on the LoCoMo long-conversation memory benchmark.

## 3. Positioning vs. prior art

This section is **non-negotiable** in the README. Pretending these don't exist is the project's biggest failure mode.

| Prior art | What they do | What ContextVM does differently |
|---|---|---|
| **MemGPT / Letta** (Packer et al., 2023 — "Towards LLMs as Operating Systems") | Full agent framework. Opinionated loop, function-calling-driven memory management. | Library, not a framework. No assumptions about your loop. Composable. |
| **LangChain memory classes** (`ConversationSummaryBufferMemory`, etc.) | Single-strategy memory implementations. | Policy framework — write your own policy in ~30 lines, compare against bundled baselines. |
| **Mem0 / Zep** | Long-term *user* memory across sessions, vector-DB backed, often paid SaaS. | Per-session *context window* management. Local, free, no DB. |
| **Anthropic prompt caching** | Cost optimization via cached prefixes. | Solves eviction, not cost. Complementary — use both. |
| **Claude `/compact`** | Single summarization strategy at session level. | Policy choice, pinning, measured tradeoffs. |

## 4. MVP-1 scope (LOCKED)

### In
- 1 provider: Anthropic Messages API
- 2 eviction policies:
  - `NaiveTruncation` (baseline — drop oldest non-pinned until fits)
  - `ImportanceScored` (composite scoring — the actual contribution)
- `MessageStore` with `pin()`/`unpin()`
- Token counter (calibrated against Anthropic's `messages.count_tokens()`)
- 3 baselines in eval grid: **Unlimited** (upper bound, no eviction) / **NaiveTruncation** / **ImportanceScored**
- 1 standard benchmark: **LoCoMo** subset
- 1 custom synthetic dataset (generated locally)
- λ-decay ablation (3 values, on Haiku, cheap)
- pip-installable, MIT, public
- README with numbers table + methodology
- 1 Jupyter demo notebook
- 90-second demo video featuring a real failure case (truncation loses a fact, ImportanceScored saves it)

### Out (→ `ROADMAP.md`)
- Compression / summarization tier → v0.2
- Additional policies (LFU, role-tiered, composite of composites) → v0.3
- Multi-provider (OpenAI, Ollama) → v0.4
- Disk swap, embeddings-based semantic importance → v0.5
- Streaming-aware partial-message eviction → v0.6

### Decisions changed after external review
- **Unlimited-context baseline added.** Gives the eval an upper bound, makes "ImportanceScored vs. NaiveTruncation" gap meaningful.
- **λ ablation added.** Three values (0.02, 0.05, 0.10) on small Haiku run. Prevents "your decay constant is a guess" interview question.
- **Pinned-overflow guard added.** Raises `BudgetExceededError` if `sum(pinned_tokens) > budget`. One-line code, documented behavior.
- **Streaming semantics documented.** Eviction runs *before* `send()`; streaming response is appended after completion. No partial-message eviction in v0.1.
- **PyPI auto-publish workflow + Show HN draft + failure-case demo added to ship checklist.**

## 5. Architecture overview

```
┌─────────────────────────────────────────────────────────────┐
│                     User application                         │
└────────────────────────────┬────────────────────────────────┘
                             │ store.add_user("...")
                             │ chat.send("...")
                             ▼
┌─────────────────────────────────────────────────────────────┐
│   AnthropicChat (adapter)                                   │
│   - Calls policy.fit(messages, budget) BEFORE send          │
│   - Streams response from Anthropic                         │
│   - Appends completed response to store                     │
└────────────────────────────┬────────────────────────────────┘
                             │
                ┌────────────┴────────────┐
                ▼                         ▼
┌──────────────────────────┐   ┌──────────────────────────┐
│  MessageStore             │   │  EvictionPolicy (ABC)    │
│  - List[Message]          │   │  - fit(msgs, budget)     │
│  - pin/unpin              │   │    → kept_msgs           │
│  - to_anthropic_payload   │   │                          │
└──────────────────────────┘   │  ├ NaiveTruncation       │
                                │  └ ImportanceScored      │
                                └──────────────────────────┘
                                            │
                                            ▼
                                ┌──────────────────────────┐
                                │  tokens.py               │
                                │  - count(msg) -> int     │
                                │  - calibrated to API     │
                                └──────────────────────────┘
```

Data flow per turn:
1. User code calls `chat.send(user_text)`.
2. Adapter appends user message to store.
3. Adapter calls `policy.fit(store.messages, budget_tokens)`.
4. Policy returns the kept subset (pinned messages always kept).
5. Adapter sends kept subset to Anthropic via Messages API.
6. Response is streamed back; on completion, full response is appended to store with `tokens` populated.

## 6. Core API (the user-facing surface)

The 5-lines-to-integrate bar:

```python
from contextvm import MessageStore, ImportanceScored
from contextvm.adapters import AnthropicChat

policy = ImportanceScored(
    budget_tokens=20_000,                          # tight for demo
    weights={"role": 0.4, "recency": 0.4, "pinned": 0.2},
    decay_lambda=0.05,                             # half-life ~14 turns
)
store = MessageStore(policy=policy)
chat = AnthropicChat(store=store, model="claude-sonnet-4-6")

store.add_system("You are a helpful assistant.", pinned=True)
response = chat.send("Hello, my name is Lekhan.")
```

Public API surface (everything else is internal):

```python
# contextvm.__init__
MessageStore
Message
NaiveTruncation
ImportanceScored
BudgetExceededError

# contextvm.adapters
AnthropicChat
```

That's it. Eight names. Small surface = fewer interview questions you can't answer.

## 7. Design decisions with rationale

Every decision below must be defendable in 60 seconds. These are interview answers in disguise.

### D1 — Library, not framework
**Decision**: ContextVM is a library you call from your existing Anthropic SDK code. No agent loop, no DSL, no runtime.
**Why**: MemGPT/Letta own the "framework" space. The whitespace is "I have a working app, I want better memory without rewriting it." Library = additive, not replacement.
**Tradeoff**: Less feature surface; users still write their own retries, tool routing, etc. That's fine — that's not our problem.

### D2 — Composite scoring formula for `ImportanceScored`
**Decision**:
```
score(msg) = w_role · role_weight(msg.role)
           + w_recency · exp(-λ · age_turns)
           + w_pinned · (∞ if msg.pinned else 0)
```
Defaults: `w_role=0.4, w_recency=0.4, w_pinned=0.2, λ=0.05`. Role weights: `system=1.0, user=0.7, tool=0.6, assistant=0.5`.
**Why**: Three orthogonal signals. Role captures structural importance (system prompts > chitchat). Recency captures conversational relevance. Pinned is an escape hatch for "I know this matters." No embeddings → no extra API cost → fits the $30 cap.
**Tradeoff**: Can't distinguish two assistant messages where one is critical and one is filler. That's the semantic gap, explicitly deferred to v0.5.

### D3 — Pinning over semantic detection
**Decision**: v0.1 supports explicit `pin=True`. No automatic semantic importance scoring.
**Why**: Semantic scoring needs embeddings (cost + complexity) and is the kind of thing where the eval becomes "did we pick the right embedding model" rather than "does eviction policy matter". Cuts the question.
**Tradeoff**: Users must pin manually. Document the "important but old" pattern in README — recommend pinning system prompts, user-provided code, and any fact the assistant explicitly stored.

### D4 — No compression in v0.1
**Decision**: Eviction is drop-only in MVP. Summarization tier is v0.2.
**Why**: Compression requires an LLM call (cost + nondeterminism in evals). Doubles engineering surface. Roughly halves shipping velocity. Cut.
**Tradeoff**: Information loss is permanent for evicted messages. Acceptable — that's the whole point of the importance scoring (drop the *least* important first).

### D5 — Anthropic-only in v0.1
**Decision**: One provider, one adapter. Other providers go in v0.4.
**Why**: Multi-provider adapter abstraction triples the surface area without changing the core contribution. The contribution is *the eviction policy framework*, not "supports N providers".
**Tradeoff**: Narrower audience day 1. Fine — we'd rather have one polished use case than three janky ones.

### D6 — Eviction runs before send, streaming response is appended on completion
**Decision**: `policy.fit()` is called synchronously before `client.messages.create()`. For streaming responses, the response is appended to the store after the stream completes (with token count from the API's final usage block).
**Why**: Eviction needs to know what to send. Token counts for the assistant's response aren't known until streaming completes. No partial-message eviction.
**Tradeoff**: A single very long streaming response can technically exceed the budget at the moment of completion. Acceptable — the *next* turn's eviction will handle it.

### D7 — `BudgetExceededError` on pinned overflow
**Decision**: If `sum(tokens(pinned_messages)) > budget_tokens`, raise loudly at the next `policy.fit()` call.
**Why**: Silent failure is worse than loud failure. If the user pins more than the budget, that's a bug in *their* code, and we should surface it.
**Tradeoff**: One more exception type users must handle. Worth it.

### D8 — Token counter: local approximation, calibrated against API
**Decision**: Use a local tokenizer (e.g., a tiktoken approximation or `anthropic.tokenize`) for hot-path counting. Once per release, run a calibration test that compares local count to `messages.count_tokens` on a fixed corpus; assert within 2% mean error.
**Why**: Calling `count_tokens` on every message is wasteful (latency + API cost). Local approximation is fast and free; calibration test prevents drift.
**Tradeoff**: Approximation error. Bounded by the calibration test, surfaced in CI.

## 8. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language | **Python 3.11** | Anthropic SDK is best-in-class for Python. M1 Air native support via Homebrew/uv. Type hints are mature. |
| Package manager | **uv** (Astral) | Fast on M1, deterministic, modern. `pip` works too but uv is the signal-positive choice in 2026. |
| Build / packaging | **hatchling** via `pyproject.toml` | Standards-compliant, no `setup.py` cruft. |
| LLM SDK | **`anthropic` (official)** | Only choice. Version pinned via lockfile. |
| Tokenizer | **`anthropic.tokenize`** if available, fallback to local approximation | API call is too expensive for hot path. |
| Testing | **pytest** + **VCR.py** | VCR records API responses → integration tests don't re-bill on every run. |
| Linting | **ruff** | Fast on M1, single tool replaces flake8/isort/black. |
| Typing | **mypy --strict** | Forces honest type signatures. Interview signal. |
| CI | **GitHub Actions** | macOS-latest (Apple Silicon) + ubuntu-latest matrices. Free for public repos. |
| Eval runner | **custom**, pandas for results | Don't pull in `lm-eval-harness` etc. — overkill, hides the work. |
| Plots | **matplotlib** (or `plotext` for terminal) | One eval plot in README. |
| Docs | **README + docstrings** for v0.1 | Skip Sphinx until v0.2. |
| Release | **GitHub Actions → PyPI Trusted Publishers** | No API tokens. Tag → published. |

Explicitly *not* using:
- LangChain (would defeat the point)
- Poetry (uv is faster)
- pre-commit (CI catches it)
- coverage badges (vanity)

## 9. Local setup on Mac M1 Air

### One-time machine setup

```bash
# Homebrew (if not installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Python 3.11 + uv
brew install python@3.11
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Project setup

```bash
cd ~/Downloads/contextvm
uv init --python 3.11
uv add anthropic pytest vcrpy ruff mypy pandas matplotlib python-dotenv
uv add --dev pytest-cov
```

### API key

```bash
# .env (gitignored)
ANTHROPIC_API_KEY=sk-ant-...
CONTEXTVM_BUDGET_USD=30        # eval runner hard-stops at 90% of this
```

### Editor

VS Code or Cursor with extensions: Python, Pylance, Ruff. That's it. No fancy config.

### Verification

```bash
uv run python -c "import anthropic; print(anthropic.__version__)"
uv run pytest --version
uv run mypy --version
```

If those three print versions, you're done with setup.

### M1 Air specifics worth noting
- Everything in the stack has native ARM wheels. No Rosetta.
- 8GB RAM is fine — LoCoMo is <100MB, no local models loaded.
- No GPU needed (we never run a model locally; we only call APIs).
- macOS-latest in CI now defaults to Apple Silicon (`-13` or later) — keep both ubuntu and macOS in the matrix to catch divergence early.

## 10. File layout

```
contextvm/
├── PROJECT.md                  # this file (private, for builder)
├── README.md                   # public-facing (Day 13)
├── ROADMAP.md                  # v0.2+ commitments
├── CHANGELOG.md
├── LICENSE                     # MIT
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── src/contextvm/
│   ├── __init__.py             # re-exports public API
│   ├── message.py              # Message dataclass + metadata
│   ├── store.py                # MessageStore
│   ├── tokens.py               # token counter + calibration
│   ├── errors.py               # BudgetExceededError
│   ├── policies/
│   │   ├── __init__.py
│   │   ├── base.py             # EvictionPolicy ABC
│   │   ├── truncation.py       # NaiveTruncation
│   │   └── importance.py       # ImportanceScored
│   └── adapters/
│       ├── __init__.py
│       └── anthropic.py        # AnthropicChat
├── tests/
│   ├── unit/
│   │   ├── test_message.py
│   │   ├── test_store.py
│   │   ├── test_tokens.py
│   │   ├── test_truncation.py
│   │   └── test_importance.py
│   └── integration/
│       ├── cassettes/          # VCR recordings (committed)
│       └── test_anthropic_chat.py
├── evals/
│   ├── README.md               # methodology
│   ├── budget.py               # $-tracking guard
│   ├── datasets/
│   │   ├── locomo.py           # loader
│   │   └── synthetic.py        # generator + loader
│   ├── policies_under_test.py
│   ├── run.py                  # main entry
│   ├── ablation_lambda.py
│   └── results/
│       └── v0.1/
│           ├── numbers.md
│           ├── plot.png
│           └── traces/         # raw JSONL
├── examples/
│   └── demo.ipynb
└── .github/workflows/
    ├── test.yml                # CI: ruff + mypy + pytest on ubuntu + macos
    └── publish.yml             # PyPI on tag
```

## 11. Implementation order

Build in this dependency order. Each step lands its own tests before the next begins.

1. `message.py` — `Message` dataclass (role, content, tokens, pinned, created_turn, metadata).
2. `tokens.py` — counter + calibration test (skipped in CI without API key).
3. `store.py` — `MessageStore.add/pin/unpin/messages/to_anthropic_payload`.
4. `policies/base.py` — `EvictionPolicy` ABC with `fit(msgs, budget) -> List[Message]`.
5. `policies/truncation.py` — `NaiveTruncation`.
6. `policies/importance.py` — `ImportanceScored` with the composite formula.
7. `errors.py` — `BudgetExceededError` + tests covering pinned-overflow.
8. `adapters/anthropic.py` — `AnthropicChat`, wrapping `client.messages.create()` (streaming + non-streaming).
9. `tests/integration/` — VCR-cassette-driven tests against a recorded 20-turn convo.
10. `evals/budget.py` — $-spent tracker, hard stop at 90% of `CONTEXTVM_BUDGET_USD`.
11. `evals/datasets/locomo.py` — loader; subset to 3 convos for dev runs.
12. `evals/datasets/synthetic.py` — generator (planted-fact pattern, configurable difficulty).
13. `evals/run.py` — orchestrator: policy × dataset matrix, writes traces + summary.
14. `evals/ablation_lambda.py` — λ ∈ {0.02, 0.05, 0.10} sweep on Haiku.
15. `examples/demo.ipynb` — end-to-end notebook with the failure case.
16. README, ROADMAP, CHANGELOG, LICENSE.
17. CI workflows.

## 12. Eval strategy

The eval suite is the resume-grade contribution. Most LLM-related GitHub repos skip it. This is the differentiator.

### 12.1 Datasets

1. **LoCoMo** (Snap Research, EMNLP 2024 — "Evaluating Very Long-Term Conversational Memory of LLM Agents")
   - 10 multi-session conversations, ~600 turns each
   - Planted facts at varying distances
   - Dev: subset of 3 conversations (cheap iteration)
   - Final: full 10 conversations (canonical run on Sonnet)
   - **Source**: HuggingFace `snap-stanford/locomo10` (verify exact dataset ID at build time)

2. **Custom synthetic** (you generate)
   - 20 conversations, parameterized by `(num_turns, fact_distance, distractor_density)`
   - Each conversation plants a fact at turn N, asks for recall at turn N+M
   - Lets you sweep `M` to characterize how each policy degrades with eviction pressure
   - Defensible because *you* designed the methodology — interview gold

### 12.2 Baselines (the eval grid)

| Baseline | What it does | Why it's in the grid |
|---|---|---|
| **Unlimited** | No eviction; full conversation sent every turn | Upper bound — ceiling for task accuracy at any cost |
| **NaiveTruncation** | Drop oldest non-pinned until fits | Lower bound — what most production code does today |
| **ImportanceScored** | Composite policy | The candidate |

The interesting metric is **gap closure**: how much of the (NaiveTruncation → Unlimited) accuracy gap does ImportanceScored close, at what fraction of Unlimited's token cost.

### 12.3 Metrics

- **Task accuracy** — Haiku-as-judge scores each model response against ground truth (0/1). Bootstrap 95% CI over conversations.
- **Effective tokens sent per turn** — average context size after eviction.
- **$ per task** — actual API cost.
- **Eviction events** — how often the policy fired.

### 12.4 λ-decay ablation

Cheap, runs on Haiku, ~$1.
- Fix dataset = 5 synthetic conversations.
- Fix policy = ImportanceScored.
- Vary λ ∈ {0.02, 0.05, 0.10}.
- Plot accuracy vs. λ.
- Pick the winner; document the chart in README.

This kills the "your decay constant is a guess" interview question dead.

### 12.5 Methodology guarantees

- **Budget cap**: `evals/budget.py` tracks $ spent; hard stops at 90% of `CONTEXTVM_BUDGET_USD`.
- **Capacity setting**: `budget_tokens=20_000` (chosen so eviction fires within ~30 turns — keeps evals cheap and informative).
- **Random seed pinned** for synthetic dataset.
- **Raw traces published** to `evals/results/v0.1/traces/` as JSONL so anyone can audit.
- **Re-run instructions** in `evals/README.md`. Anyone with an Anthropic key can reproduce.

## 13. Budget plan ($30 hard cap)

| Bucket | Strategy | Estimate |
|---|---|---|
| Unit tests | No API calls | $0 |
| Integration tests | VCR cassettes, recorded once | $2 |
| Dev eval sweeps (3×) | Haiku-as-task-model, 3-convo LoCoMo subset + 5 synthetic | $9 |
| λ ablation | Haiku, 5 synthetic convos × 3 λ values | $1.50 |
| Canonical eval (Sonnet) | Full LoCoMo (10) + synthetic (20), 3 baselines incl. Unlimited | $14 |
| Calibration / smoke tests | A few `count_tokens` calls, small synthetic runs | $1 |
| Buffer | | $2.50 |
| **Total** | | **$30** |

### Hard rules to enforce the cap

1. All iteration evals on Haiku 4.5 (~5× cheaper than Sonnet).
2. Dev runs use LoCoMo subset (3 convos), not full set.
3. `evals/budget.py` hard-stops at $27 spent (90% of cap).
4. `make eval` prints projected cost before each run; requires `--yes` to spend more than $5 in one invocation.
5. Token-count locally; only verify against `messages.count_tokens` once per release.

### Failure mode

If you blow $30, the cause will be one of:
- You ran the full canonical eval more than once. (Don't — iterate on Haiku, run Sonnet last.)
- You didn't subset LoCoMo during dev.
- You added compression and didn't realize each compression call is a billed completion.

## 14. Sprint plan — 14 days (up to 40 hrs/week)

### Week 1: Foundation + library (~35 hrs)

| Day | Tasks | Hrs |
|---|---|---|
| **1 (Mon)** | `uv init`, `pyproject.toml`, CI skeleton, `Message`, `MessageStore` basics, unit tests | 6 |
| **2 (Tue)** | `tokens.py` + calibration test, `EvictionPolicy` ABC, `NaiveTruncation` + tests | 5 |
| **3 (Wed)** | **Own the `ImportanceScored` design.** Implement composite scoring. Unit tests on synthetic message sequences. | 7 |
| **4 (Thu)** | `ImportanceScored` edge cases: ties, empty store, all-pinned overflow → `BudgetExceededError`. More tests. | 5 |
| **5 (Fri)** | `AnthropicChat` adapter (streaming + non-streaming). VCR-recorded integration tests. | 6 |
| **6 (Sat)** | `examples/demo.ipynb` skeleton. Dogfooding session — actually use the library, fix what's awkward. | 4 |
| **7 (Sun)** | Buffer / catch-up / refactor based on dogfooding | 3 |

### Week 2: Evals + ship (~36 hrs)

| Day | Tasks | Hrs |
|---|---|---|
| **8 (Mon)** | `evals/budget.py`. LoCoMo loader. Smoke run on 1 conversation × 3 baselines on Haiku. | 5 |
| **9 (Tue)** | Synthetic dataset generator. Sweep `M` (recall distance). | 5 |
| **10 (Wed)** | Eval runner (`evals/run.py`). Metric collection, bootstrap CIs, results writer. | 5 |
| **11 (Thu)** | Full dev eval on Haiku (3 LoCoMo convos + 20 synthetic × 3 baselines). λ ablation. Iterate on policy weights. | 6 |
| **12 (Fri)** | Canonical eval on Sonnet (10 LoCoMo + 20 synthetic × 3 baselines). Generate the README plot. | 4 |
| **13 (Sat)** | README final: thesis, install, 5-line example, **numbers table**, MemGPT comparison, methodology. ROADMAP. CHANGELOG. | 6 |
| **14 (Sun)** | 90-second demo video (with failure case). PyPI release via GH Actions. Show HN draft. | 5 |

### Slack
~10 hrs unallocated. You will use them. Plan accordingly.

### Definition of "Day N done"
Every day ends with: tests green, ruff clean, mypy clean, committed to main. Otherwise it's not done.

## 15. Ship checklist

Tick every box before claiming v0.1 shipped.

### Code
- [ ] `pip install contextvm` works on clean Python 3.11 venv (verified on M1 Air)
- [ ] `pip install contextvm` works on Ubuntu (CI green)
- [ ] `from contextvm import MessageStore, ImportanceScored, NaiveTruncation, BudgetExceededError` works
- [ ] `from contextvm.adapters import AnthropicChat` works
- [ ] Unit test coverage ≥85% on `policies/` and `store.py`
- [ ] Integration tests pass via VCR (no live API needed in CI)
- [ ] `mypy --strict` clean
- [ ] `ruff check` clean

### Docs
- [ ] README has: thesis, install, 5-line example, **numbers table vs. NaiveTruncation + Unlimited**, MemGPT comparison paragraph, methodology, link to `evals/results/v0.1/`
- [ ] `evals/README.md` — full methodology, how to reproduce
- [ ] `evals/results/v0.1/numbers.md` — raw numbers with bootstrap CIs
- [ ] `evals/results/v0.1/plot.png` — accuracy vs. eviction-pressure curve, 3 baselines overlaid
- [ ] `evals/results/v0.1/traces/` — public JSONL traces
- [ ] ROADMAP.md — v0.2+ commitments
- [ ] CHANGELOG.md — v0.1 notes
- [ ] LICENSE — MIT
- [ ] `examples/demo.ipynb` — end-to-end, runnable

### Distribution
- [ ] Published to PyPI as `contextvm` (or `contextvm-py` if taken)
- [ ] GitHub repo public, MIT, pinned on profile
- [ ] CI green on `ubuntu-latest` + `macos-latest`
- [ ] 90-second demo video (Loom or asciinema) — features a real failure case (NaiveTruncation loses a planted fact, ImportanceScored retains it)
- [ ] Show HN draft written (lead with $30 eval cost + numbers table)
- [ ] One blog post draft addressing "important-but-old" tradeoff

### Defensibility (the interview-prep box)
- [ ] You can answer all 10 questions in Section 18 in 60 seconds each, without checking the repo

## 16. Distribution & launch

### Day-13 publish
- `pyproject.toml` → version `0.1.0`
- Tag `v0.1.0` on GitHub
- GH Actions publishes to PyPI via trusted publishers (no token in repo)

### Day-14 launch
- **Show HN post**: lead with the $30 eval cost and the numbers table. Title draft: *"Show HN: ContextVM – LLM context-window eviction as a library, benchmarked"*
- **r/LocalLLaMA** mirror post.
- **X/Twitter** thread: the failure-case demo video + numbers table.
- **LinkedIn**: announcement with the README link. Tagged for AI infra / Anthropic-adjacent recruiters.

### Week-3+
- Blog post on personal site / Substack: "Why I picked recency-decay over LRU — and what the eval showed"
- Draft PR against [Anthropic cookbook](https://github.com/anthropics/anthropic-cookbook) showing ContextVM integration. Piggyback distribution.
- Submit to [Awesome Anthropic](https://github.com/anthropics/awesome-claude) lists (if accepting).

## 17. Resume positioning

### CV bullet (verbatim — adjust numbers post-eval)

> **ContextVM** (Python, MIT) — Pluggable context-window memory library for LLM applications. Implemented composite eviction policy (role-weighted + recency-decayed + pinned regions), benchmarked against naive truncation and unlimited-context upper bound on the LoCoMo long-conversation memory benchmark: closed **X%** of the truncation-to-unlimited accuracy gap at **Y%** of unlimited's token cost. Framework-agnostic, calibrated token counting, published evaluation traces. *Stack: Python 3.11, Anthropic SDK, pytest, GitHub Actions, LoCoMo.*

### One-line elevator pitch
*"A small library that makes LLM context-window management measurable — like a memory allocator with benchmarks."*

### Why this works for hiring
- **AI infra startups** (Letta, Modal, Baseten, LangChain): exact systems thinking they hire for.
- **Anthropic-adjacent / dev tooling**: the library they wish they'd shipped.
- **Generalist SWE-with-AI roles**: shows shipping discipline + measurement maturity.
- **Senior reviewer recognition**: eval rigor + cost discipline + explicit MemGPT positioning are all rare signals.

## 18. Interview prep — 10 questions with answers

You must be able to answer each of these in 60 seconds *without checking the repo*.

**Q1: Why a library and not a framework like MemGPT?**
> MemGPT is great if you're building a new agent from scratch. But most teams already have a working app; they just need better memory without rewriting. A library lets them adopt ContextVM in 5 lines. Different audience, not a competitor.

**Q2: Why this scoring formula? Why not LRU?**
> LRU collapses three signals into one (recency only). Real conversations have structural importance (system prompts), recency, and explicit "this matters" pins. My composite separates those so you can tune weights per app. I chose recency-decay over LRU because it's continuous — there's no sharp eviction cliff, which my eval showed mattered on long conversations with mid-distance facts.

**Q3: How did you pick λ = 0.05?**
> Ran an ablation: λ ∈ {0.02, 0.05, 0.10} on the synthetic dataset. 0.05 (half-life ~14 turns) won. Plot's in the README.

**Q4: What about important-but-old messages?**
> v0.1 expects the user to pin them. Automatic semantic detection is v0.5 because it requires embeddings — extra cost, extra failure mode in evals. Documented this tradeoff explicitly in the README so users aren't surprised.

**Q5: How does eviction interact with streaming?**
> Eviction runs before send. The streaming response is appended after the stream completes, with token count from the API's usage block. No partial-message eviction in v0.1.

**Q6: Why no compression?**
> Compression doubles engineering surface (extra API calls, nondeterminism in evals) and would have pushed shipping past 2 weeks. It's the v0.2 headline feature.

**Q7: How big is your eval?**
> 10 LoCoMo conversations (avg 600 turns) + 20 synthetic conversations × 3 baselines. Bootstrap 95% CIs over conversations. Raw traces published for audit.

**Q8: How does your token count stay accurate?**
> Local approximation in the hot path, calibrated once per release against `messages.count_tokens` on a fixed corpus. Calibration test fails CI if mean error exceeds 2%.

**Q9: What's the worst failure mode of ImportanceScored?**
> An assistant message that's old, unpinned, and structurally low-priority but semantically critical. Recency decay drops it; my policy has no way to know it mattered. That's exactly the gap that v0.5's semantic scoring closes.

**Q10: Why didn't you support OpenAI?**
> One provider in v0.1 because the contribution is the policy framework, not provider breadth. Adapter pattern in `adapters/` is already abstract; OpenAI is a ~150-line addition I scheduled for v0.4.

## 19. Roadmap (post-MVP)

Public in `ROADMAP.md`. Shows momentum after launch.

- **v0.2 — Compression tier**. Summarization-based compression as an alternative to drop. Configurable via `policy.compress_threshold`. Will need careful eval design (compression is an LLM call, nondeterministic).
- **v0.3 — More policies**. `LFU`, `RoleTiered`, `Composite` (combines multiple policies).
- **v0.4 — Multi-provider**. `OpenAIChat`, `OllamaChat`. Adapter pattern already in place.
- **v0.5 — Semantic importance**. Embeddings-based scoring (configurable embedder). Solves the "important but old" gap.
- **v0.6 — Streaming-aware partial-message eviction**.
- **v1.0 — Stability promise**. API freeze.

## 20. References

### Papers
- Packer et al., **MemGPT: Towards LLMs as Operating Systems**, 2023. [arxiv:2310.08560](https://arxiv.org/abs/2310.08560)
- Maharana et al., **Evaluating Very Long-Term Conversational Memory of LLM Agents** (LoCoMo), EMNLP 2024. [arxiv:2402.17753](https://arxiv.org/abs/2402.17753)

### Repos to study (not copy)
- `cpacker/MemGPT` (now `letta-ai/letta`)
- `mem0ai/mem0`
- `langchain-ai/langchain` — `langchain/memory/` directory

### Docs
- Anthropic Messages API: https://docs.anthropic.com/en/api/messages
- Anthropic prompt caching: https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching
- uv: https://docs.astral.sh/uv/
- PyPI Trusted Publishers: https://docs.pypi.org/trusted-publishers/

### Datasets
- LoCoMo on HuggingFace: search `locomo` — verify exact ID at build time

## 21. Glossary

- **Context window** — The token budget the model can attend to per request.
- **Eviction** — Removing messages from the in-memory store before sending to the model.
- **Eviction policy** — A pluggable strategy for deciding which messages to keep when the budget is exceeded.
- **Pinning** — Explicit user marker that a message must never be evicted.
- **Importance score** — A composite numeric score combining role, recency, and pinned status.
- **λ (lambda)** — Decay constant in the recency term. Higher λ = faster decay = older messages dropped sooner.
- **Budget** — Token cap for the context window. Set by `budget_tokens`.
- **Calibration test** — Verifies local token counter stays within 2% of API's `count_tokens`.

---

## Starting a fresh Claude Code session on Day 1

When you open a new session in `~/Downloads/contextvm`:

> "Read PROJECT.md end to end. Then start Day 1 of Section 14. Do not deviate from MVP scope in Section 4. Confirm you've understood by listing the 3 most important constraints before writing any code."

That's the kick-off prompt. The spec is self-contained — a fresh session can pick this up cold and ship.
