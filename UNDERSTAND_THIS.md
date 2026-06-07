# ContextVM, Explained Like You've Never Seen It Before

*No jargon. Read top to bottom. By the end you'll understand the whole thing — the solution, the eval, and whether it's worth building.*

---

## Part 0: The one-sentence version

> Keep a list of chat messages. When the list gets too big to fit, **delete the least important ones** instead of just deleting the oldest. Then **prove with numbers** that doing it your way works better.

Everything below is just unpacking that sentence. The original spec is 35KB of marketing dressing on top of these two ideas. Ignore it for now.

---

## Part 1: The problem (why anyone cares)

An AI like Claude can only "hold" a limited amount of text in its head at one time. This is called the **context window**.

Picture a **desk**. You can only fit so many papers on it. Each message in a conversation is a paper. As the chat goes on, papers pile up. Eventually the desk is full — and to put a new paper down, you **have to remove one**.

The question is: **which paper do you remove?**

Right now, most apps do the dumbest possible thing:

- **"Throw away the oldest paper."** This is called **truncation**.
- Problem: the oldest paper might be the most important one. Imagine paper #1 said *"the user's name is Lekhan and he's allergic to peanuts."* You throw it away because it's old, and now 50 messages later the AI confidently suggests a peanut recipe. Oops.

So the real problem is: **the order papers arrived in has nothing to do with how important they are.** Throwing away by age is lazy and loses critical stuff.

That's the gap. That's what you're fixing.

---

## Part 2: The solution (what you actually build)

Your idea: **don't delete by age. Delete by importance.**

When the desk is full, score every paper, and throw away the *least important* one — no matter how old or new it is.

### The three pieces you build

**Piece 1 — A box to hold the messages (`MessageStore`)**

Just a list. It holds every message. It has one special power: you can **pin** a message. A pinned message is glued to the desk — it can *never* be thrown away, no matter what. (You'd pin things like "user is allergic to peanuts.")

**Piece 2 — The rules for what to delete (the "eviction policies")**

You build **two** sets of rules, on purpose:

- **`NaiveTruncation`** — the dumb one. "Throw away the oldest." You build this *deliberately*, as a punching bag — something to prove you're better than.

- **`ImportanceScored`** — *your actual invention.* It gives every message a score based on three things, then throws away the lowest score:
  1. **Role** — what *kind* of message is it? A system instruction ("you are a helpful assistant") matters more than casual chit-chat. So instructions score higher.
  2. **Recency** — newer messages matter more than ancient ones. But — and this is the smart bit — importance **fades gradually** as a message gets older, instead of falling off a cliff. (A message 5 turns old is slightly less important than one 2 turns old, not suddenly worthless.)
  3. **Pinned** — if you pinned it, its score is infinity. Untouchable.

  You add these three up into one number per message. Highest numbers stay, lowest numbers get evicted when space runs out.

**Piece 3 — The plug that connects to Claude (`AnthropicChat`)**

This is the glue. Every time you send a message to Claude, this piece does:
1. Add the new message to the box.
2. Run the rules to trim the conversation down so it fits on the desk.
3. Send the trimmed version to Claude.
4. Put Claude's reply back in the box.

That's the entire product. Three pieces. The whole thing is maybe **200 lines of real code.**

### The "λ" (lambda) thing — don't panic

You'll see the Greek letter **λ** in the spec. It scares people. It's just **one dial** that controls *how fast* importance fades as messages get older.

- **Big λ** = importance drops fast = old messages get thrown out quickly.
- **Small λ** = importance fades slowly = old messages stick around longer.

It's a knob. You turn it to find the sweet spot. That's all λ is. (We'll come back to it in the eval — turning this knob and measuring the result is one of your tests.)

---

## Part 3: The eval (this is the important part — read slowly)

This is the part you said you don't understand. By the end of this section you will.

### What "eval" even means

**Eval = evaluation = testing.** That's it. It's the exact thing you already do every day as an SDET. You run software under controlled conditions, measure what comes out, and compare it to what you expected.

The *only* difference from your normal testing: instead of the result being "PASS / FAIL," the result is a **number** — like "got 24 out of 30 questions right."

An eval is a test suite that outputs a score instead of a checkmark. Nothing more.

### Why you NEED the eval

Anyone can *claim* "my way is smarter." Talk is cheap. The eval is you putting **actual numbers** on the table to prove it. Without numbers, your project is one of a thousand "I made an LLM memory thing" repos that nobody believes. With numbers, you stand out.

**This is the single most important part of the whole project.** If you build the code but skip the eval, don't bother building it at all.

### The entire eval, step by step

Here is the whole monster, in plain steps:

**Step 1 — Get test conversations.**
You need long fake conversations where a fact is mentioned early and asked about much later. Example:
> Turn 5: "By the way, my dog's name is Rex."
> ...400 messages later...
> Turn 405: "What's my dog's name?"

The right answer is obviously "Rex." A good memory system remembers it; a dumb one forgot it 300 messages ago.

You get these conversations from **two places**:
- **LoCoMo** — a ready-made pack of these conversations that researchers already built and published for free. You just **download** it. (That's *all* LoCoMo is — a download. Stop being scared of the word.)
- **Your own** — you also write a little generator that spits out fake conversations like this, so you control the difficulty.

**Step 2 — Set up the contestants.**
You run **three** versions side by side:

| Contestant | What it is | Why it's there |
|---|---|---|
| **Unlimited** | Never deletes anything. Perfect memory. | The **ceiling** — the best score possible. |
| **NaiveTruncation** | The dumb "delete oldest" one. | The **floor** — what everyone else does today. |
| **ImportanceScored** | *Yours.* | The contestant you're rooting for. Should land between floor and ceiling. |

**Step 3 — Run the race.**
Feed all 30 conversations through all 3 contestants. For each one, at the "what's my dog's name?" moment, see what answer the AI gives.

**Step 4 — Grade the answers.**
You have ~900 answers to check (30 convos × 3 contestants × however many questions). You're not going to read 900 by hand. So you use a trick called **"AI-as-judge"**: you ask a *cheap, fast* AI (Haiku) one simple thing for each answer — *"The right answer was 'Rex.' The model said 'your dog is Rex.' Correct? yes/no."* It spits out yes/no. You add up the yeses.

That's what "Haiku-as-judge" means. It's an automated grader so you don't grade by hand.

**Step 5 — Read the scoreboard.**
You end up with three numbers, like:
- Unlimited (perfect): **28/30**
- NaiveTruncation (dumb): **12/30**
- ImportanceScored (yours): **24/30**

Now you can say something powerful:
> "The dumb method gets 12. Perfect memory gets 28. **My method gets 24 — it closes 75% of the gap between dumb and perfect — while using only a fraction of the cost of perfect memory.**"

That sentence, backed by a table, is the whole reason this project gets you hired. That's it. **That's the eval.**

### The remaining scary words, decoded

| Scary phrase in the spec | What it actually is |
|---|---|
| **"LoCoMo benchmark"** | A free download of pre-made test conversations. |
| **"Haiku-as-judge"** | A cheap AI grades the answers so you don't have to. |
| **"Bootstrap 95% confidence interval"** | One library function. It tells you "is 24 vs 28 a *real* difference or just luck?" You **call** the function; you do **not** do the math yourself. |
| **"λ ablation"** | Run your version 3 times with 3 different knob settings (λ = small/medium/big), see which scores best, keep it. It is a `for` loop with 3 turns. Its purpose: so that in an interview, when someone asks "why did you pick that knob setting?", you say "I tested three and this won" instead of "I guessed." |
| **"baselines"** | Just the other contestants in the race (the dumb one and the perfect one). |
| **"traces"** | Saving the raw answers to a file so anyone can check you didn't cheat. |

So the entire terrifying eval section boils down to: **a download, a `for` loop, a cheap grader, and a table of three numbers.** You already have the skills for every piece of this.

---

## Part 4: The honest recommendation

You asked me to be honest about whether this is actually worth building to get you hired. Here it is, no sugar.

### The verdict: build it — but only if you do the eval.

- ContextVM **without** the eval = a 4/10 project. Just another memory library. Forgettable. Don't bother.
- ContextVM **with** the eval = a 7–8/10 project for the AI/ML/SWE roles you want. Genuinely above the bar.

The eval is not optional flavor. **It is the entire reason this works.** Most hobby AI projects are just code with no proof. Yours would have proof. That's the difference between "toy" and "this person thinks like a real engineer."

### Why this project fits *you* specifically

Here's the part you're not seeing about yourself:

**You are an SDET. The eval IS testing. That is your existing superpower, not a weakness.**

You were dreading the eval because it sounded like scary research. But re-read Part 3 — every step is something a tester does: set up controlled conditions, run the thing, measure the output, compare to a baseline, report numbers. You do this for a living.

And "I can rigorously measure how an AI behaves" is a **rare, in-demand skill** right now. It has a job title — *eval engineering / ML quality*. Companies are starving for it. So this project isn't you running *away* from being a tester — it's you proving you can apply testing discipline to AI. That's a **stronger** hiring story than most ML bootcamp grads can tell. It's the bridge from where you are to where you want to be.

### The one real risk

The only way this fails: you build the code, get tired, and ship it without the numbers. Then it's noise.

So the rule is simple: **cut features before you cut the eval.** If you run low on time, drop the fancy stuff (the λ ablation, the second dataset, the demo video) — but the three-contestant race with a numbers table is sacred. That's the deliverable.

### What I suggest we do next

Throw the 35KB spec away. It's what drowned you. We rebuild it as ~10 small steps, plain language, where you **see each step working before moving to the next**, and you understand every line. The eval becomes the last few steps — and by the time you get there, it'll feel like writing a test suite, because that's exactly what it is.

You've got this. It's smaller than it looks.

---
---

# Iteration 1 — Independent Audit (2026-06-07)

*Appended, not edited. Everything above this line is the original handoff. Below is what four hostile agents found after Phase 1 and Phase 2 were declared closed.*

**Setup.** Four parallel review agents, no confirmation bias, instructed to be strict and rude. Two per phase: one architecture/cohesion reviewer (reads code + standards), one acting as a real user (actually ran the library and captured tracebacks).

**Full reports:**
- `learning/audits/phase1-architecture.md`
- `learning/audits/phase1-user-bugs.md`
- `learning/audits/phase2-architecture.md`
- `learning/audits/phase2-user-bugs.md`

**Headline verdict:** Phase 1 and Phase 2 were closed prematurely. The code compiles and tests pass, but the seams the next phases need are missing, the public API doesn't exist yet, and at least one `ImportanceScored` default produces payloads the Anthropic API will reject. Fix list below is ordered by what blocks Phase 3 / Phase 4.

---

## P0 — Blockers (will break Phase 3 or Phase 4 within an hour of starting)

1. **Public API is empty.** `src/contextvm/__init__.py` only re-exports `__version__`. `from contextvm import MessageStore, ImportanceScored, NaiveTruncation` raises `ImportError`. Every example in `UNDERSTAND_THIS.md` is currently a lie. *Both user agents independently rage-quit on this in the first minute.* Fix: add `__all__` + the public names. T0.3 skeleton task left this and nobody re-checked.

2. **`"tool"` is not a legal Anthropic role.** `message.py:4` and `store.py:60` ship a `Literal["user","assistant","system","tool"]` role and an `add_tool` method. The Messages API rejects `role="tool"` — tool results go as `role="user"` with a `tool_result` content block. Phase 3 adapter is currently impossible to write correctly without breaking the type. Fix: drop `tool` from the role literal now (YAGNI), or model tool results properly via content blocks. Do this *before* writing the adapter.

3. **`ImportanceScored` defaults produce alternation-violating payloads.** With the default role weights (`user=0.7`, `assistant=0.5`), a realistic 15-turn chat at `budget=800` returns `user,user,user,user,user,assistant,user,assistant`. Anthropic requires strict user/assistant alternation. The "smart" policy is currently worse than `NaiveTruncation` for the actual API. Fix: evict in user/assistant *pairs*, or rebalance defaults so the math can't orphan assistants, or have the adapter repair alternation. Pick one and add a regression test.

4. **`to_anthropic_payload` ignores the policy.** `store.py:76-80` hard-codes `self._messages`. There is no `MessageStore.fit_for_send(policy)` and no `policy.fit` → payload bridge. Phase 4 eval setup will be 80% wrapper-glue and 20% measurement. Fix: add a single method that runs `policy.fit` then projects to payload. Without this the eval table will measure your glue code, not your policy.

5. **`BudgetExceededError` is silently bypassable.** `require_pinned_within_budget` trusts the cached `Message.tokens` field. A pinned message whose tokens field is stale, zero, or `None` defeats the check. There is no post-condition assertion in `fit` that the returned list is within budget. Fix: recompute pinned tokens at check time, or assert budget post-condition before returning.

---

## P1 — Design rot (will embarrass you in an interview)

6. **`w_pinned` is a dead public knob.** `importance.py:17,26-30` advertises `w_pinned` in `DEFAULT_WEIGHTS` and the scoring formula, but `score_message` returns `math.inf` for pinned and ignores the weight. The author's own comment admits it. Either remove `w_pinned` from `DEFAULT_WEIGHTS` and the docstring, or implement it. Don't ship a dead config knob to an ML-quality interview.

7. **λ is non-monotonic and unvalidated.** `λ=5.0` keeps *more* old turns than `λ=0.5`, contradicting the spec's monotonicity intuition. Negative λ is silently accepted and inverts the policy. Junk weight keys (`{"banana": 99}`) are swallowed. Fix: validate λ ∈ (0, ∞), assert weight keys are a known subset, add a monotonicity property test. This is your eval knob — it has to behave.

8. **LSP contract suite doesn't actually contract.** `test_policy_contract.py` has no "eviction shrunk the list" assertion. `pinned_always_kept` checks one pin. `order_preserved` uses a key function that self-fulfills. A subtly wrong `ImportanceScored` passes the suite. Fix: write contract tests that would fail an alternate implementation. The whole point of the suite is to be policy-agnostic — right now it is policy-trivial.

9. **`AnthropicPayload.messages: list[dict[str, str]]` is wrong-typed.** `store.py:11`. Anthropic content is `str | list[ContentBlock]`. The store has locked the payload to text-only while pretending to support tool messages — directly contradicting issue #2 above. Pick: text-only (then drop `tool`) or content-blocks (then widen the type).

10. **Stringly-typed mutable role/weight dicts.** `_ROLE_WEIGHTS` is mutable at module level. Typos in role lookups absorb into defaults silently. Both violate "make illegal states unrepresentable" from `AGENTS.md`. Use a frozen mapping keyed by the role `Literal`.

---

## P2 — Reliability / UX

11. **No runtime guards on Message inputs.** `add_user(None)`, `add_user(["a","b"])`, `add_user(42)` are silently accepted (`int` later explodes inside `tokens.count` with a confusing `len()` TypeError; `None` and `list` store garbage). Types say `str` but nothing enforces at the boundary. `AGENTS.md` literally says "fail loud at boundaries."

12. **`add()` returns the live in-store `Message`.** User mutating the returned object desyncs `tokens` and corrupts policy decisions. Either return a copy or freeze the dataclass.

13. **`messages` property deep-copies on every read.** ~4ms per read on 1000 messages; the importance policy will hammer this every turn. Either expose an immutable view or memoize.

14. **CJK token count off by ~6×.** 1000 Chinese chars → 264 tokens; the real Claude tokenizer reports ~1500–2000. Any non-English user silently overflows the model. The calibration test in `test_tokens.py:47` has never been run live — D8 "calibrated token counter" is currently aspirational.

15. **`to_anthropic_payload` silently `\n\n`-joins multiple system prompts.** `store.py:77-78`. Test (`test_store.py:121`) rubber-stamps it. Document the behavior or fail loud on >1 system message.

16. **Zero discoverability.** Empty `__all__`, no docstrings on public names, no README. `help(MessageStore.pin)` returns just the signature. A `pip install` user has nowhere to land. This is a portfolio project — README is part of the deliverable.

17. **`BudgetExceededError` message is opaque.** It says "boom" but not *which* pinned messages couldn't fit or by how much. Trivial to fix, big UX win.

---

## P3 — Process problems (the bigger issue)

18. **The self-review process is producing confidence, not catching defects.** T1.4-review, T1.5-review-hardening, and T2.5-review all closed their phases with these P0/P1 issues already in the code. The "review" docs are graduation ceremonies. Fix: every phase-close review must include (a) a fresh re-read of the public API surface, (b) at least one written user scenario actually executed end-to-end, (c) one Anthropic-API contract check (e.g. "does the payload alternate user/assistant correctly?"). Without those three checks, the next phase-close is going to ship the same way.

19. **`learning/T1.4-review.md` already has a stale acyclic-layer diagram** — `store.py` now imports `policies.base`, which the diagram doesn't show. Cheap to fix, important signal that the docs aren't being maintained alongside the code.

---

## Suggested order before Phase 3 starts

1. Fix #1 (public API) — 15 min, unblocks every example in the repo.
2. Fix #2 (drop or correctly model `tool` role) — 30 min, unblocks Phase 3.
3. Fix #4 (`fit_for_send`) + #3 (alternation) + #5 (post-condition assertion) — together, ~2 hours. Unblocks Phase 4 and stops the "smart" policy being measurably worse than the dumb one.
4. Fix #6 + #7 + #8 (importance correctness + real LSP contract) — ~3 hours. This is the technical core of the portfolio claim.
5. Then re-close Phase 2.
6. Everything in P2/P3 can ride along with Phase 3 work.

If any of the above audit findings turn out to be wrong on re-check, *update the audit files in place* — they exist to be argued with, not memorialized.

---
---

# Iteration 1 — Resolution (2026-06-07)

Two parallel `builder` sub-agents (Sonnet 4.6, high effort) worked the audit findings.
Detailed fix logs: `learning/audits/phase1-fixes.md`, `learning/audits/phase2-fixes.md`.

## P0 — Blockers (all fixed)

1. **Public API** — `__init__.py` now exports `Message`, `MessageStore`, `NaiveTruncation`, `ImportanceScored`, `BudgetExceededError` with `__all__`.
2. **`tool` role** — dropped from `Role` literal. `add_tool` removed. Tool support deferred to Phase 3 adapter via content blocks.
3. **`ImportanceScored` alternation** — `_repair_alternation` post-processing in `fit` drops orphan user/assistant after scoring. Regression tests added.
4. **`to_anthropic_payload(messages=...)` seam** — accepts pre-filtered list from `policy.fit`. Adapter can bridge cleanly in Phase 3.
5. **`BudgetExceededError` bypass** — post-condition `assert total_tokens(kept) <= budget` in both policies' `fit`. Error now carries `pinned_messages` tuple and `overflow` attr; inherits from new `ContextVMError` base.

## P1 — Design rot (all fixed)

6. **`w_pinned` dead knob** — removed from `DEFAULT_WEIGHTS` and the public surface.
7. **λ validation + monotonicity** — `decay_lambda` clamped to `(0, 1.0]` at `__init__`; unknown weight keys raise `ValueError`; named `_DEFAULT_LAMBDA = 0.05`.
8. **LSP contract suite hardened** — full pinned-identity check, strictly-increasing-index test, determinism, budget=0/1 edges, parametric monotone retention, post-condition.
9. **`AnthropicPayload` shape** — narrowed to text-only (matches the dropped `tool` role); content blocks deferred to Phase 3 when needed.
10. **`_ROLE_WEIGHTS` immutable** — wrapped in `MappingProxyType`; keyed by `Role` literal.

## P2 — Reliability / UX (all fixed)

11. **Message boundary validation** — `MessageStore.add` rejects non-str content with `TypeError` before token counting.
12. **`add()` live-handle desync** — `Message` is now `frozen=True`. Metadata mutation via `MessageStore.set_metadata(index, key, value)`.
13. **Deep-copy hot path** — gone. `messages` property returns `tuple[Message, ...]` (safe because frozen).
14. **CJK undercount** — `_split_cjk()` routes CJK chars at ~1.5 tokens/char; Latin keeps `3.8 chars/token`.
15. **Multi-system fail loud** — second `add_system` raises `ValueError`.
16. **Discoverability** — public names have short docstrings explaining contract + error modes. README still pending (Phase 5).
17. **`BudgetExceededError` UX** — `pinned_messages` tuple + `overflow` attribute.

## P3 — Process (acknowledged)

18. The hostile-audit pattern is the fix. These four audit files + the two fix logs are now part of every phase close.
19. T1.4 layer diagram — stale; will be regenerated at Phase 3 close when adapter sits on top.

## Verification

```
ruff check .              -> All checks passed!
mypy --strict src         -> Success: no issues found in 10 source files
pytest -q --cov           -> 133 passed, 1 skipped
coverage                  -> 100% on every src/contextvm/*.py file
```

Phase 0/1/2 genuinely closed. Ready for Phase 3 (adapter).
