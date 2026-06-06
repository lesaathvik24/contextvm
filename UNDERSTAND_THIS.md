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
