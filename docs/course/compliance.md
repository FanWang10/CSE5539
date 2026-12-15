# Course Requirements: Where We Stand

*Checked 2026-10-07 against `final_project_handout.pdf` (CSE 5539, AU2026), extracted to
[`FINAL_PROJECT_REQUIREMENTS.txt`](requirements.txt). Requirement text is quoted;
the assessment under each is ours.*

---

## 1. Theme fit — and we are on the handout's own first listed topic

The handout defines the theme as **"constrained driven progress in language modeling research"** and
lists possible directions. Ours is the first one, verbatim:

> **"Efficient Reasoning and Test-Time Computation.** Language models can spend additional computation
> at inference time by generating longer reasoning traces, sampling multiple answers, or revising their
> outputs. This project investigates how to use that computation effectively. Possible directions
> include **comparing reasoning strategies under a fixed budget**, **adapting the amount of computation
> to problem difficulty**, or **developing criteria for when a model should stop reasoning**. You can
> evaluate trade-offs between accuracy, response length, latency, and computational cost across
> different tasks."

**All three named directions are exactly what we did**, and the fourth sentence is a description of our
contribution 3 (§4.4's diagnostic: when should a model stop) and our noise-floor measurement
(evaluating trade-offs while establishing whether the measurement can support them). **This is not a
stretch of the theme; it is the handout's own example.**

The handout also permits the analytical mode we chose:

> "You can also do a more analytical project: pick some problem and try to characterize it in greater
> depth. What does the data tell us? What does this tell us about language or about how we should
> design our NLP systems?"

and is explicit that a measurement contribution counts:

> "This project is not graded on how good your results are, as long as you can convincingly show that
> you've done something."

---

## 2. Deliverables and status

| deliverable | points | requirement | status |
| --- | --- | --- | --- |
| Proposal | 10 | 1–2 pages, ACL template, problem + data + prior work + plan | **submitted** (in the repo appendix) |
| Check-in | 15 | 2–4 pages, respond to proposal feedback, more related work, **preliminary results** | **submitted**; superseded many times over |
| **Final report** | **65** | **ACL/NeurIPS style, ~8 pages excluding references, ≥5–10 citations** | **draft complete; 3 gaps below** |
| Final presentation | 10 | 10–15 min, problem + methodology + results | **not yet produced** |

---

## 3. Final report: the grading criteria, one by one

The handout says grade "starts from a base score of 55/65 for projects that are executed according to
the specification laid out here", then moves on four criteria.

### Scope — *"Was the scope appropriate?"*

**Strong.** Five open-weight models across two families (1.5B–32B), two benchmarks (MATH500 and AIME),
two machines, ~40 completed runs, all with per-question records released. **The scope was also
deliberately reduced where the evidence demanded it**: the difficulty-estimator framework we proposed
was falsified and we report that rather than completing it.

### Clarity/Writing — *"clearly convey a core idea/hypothesis … situate it with respect to related work"*

**Strong, with one structural gap.** The core claim is stated in the abstract's first sentence of each
contribution, related work is a dedicated section with per-claim verification status, and §8 documents
the measurement hazards. **Gap: there is no Ethical Considerations section**, and the handout asks for
one at the proposal stage that carries into the report as part of "a broader trend in the research
community to include such statements as part of published research."

### Implementation/Soundness — *"Is the experimental design correct?"*

**Strong, and this is where the project is most defensible.** Matched seed and answer cap throughout;
Wilson intervals; verified per arm that the budget flag actually bound; five scripts that re-derive
every quoted number from the per-question records rather than reading a cached summary; and **six
withdrawn claims reported with their causes**, one of which was found by the toolkit we wrote.

### Results/Analysis — *"whether positive or negative, motivate them … If things didn't work, why?"*

**Strong.** Four measurements plus three negative results, each motivated. **Explicitly included
because the handout asks for it:** baselines from the literature (Snell et al.'s probe cost, the
Coupling Tax's `F_L` fit), our own baselines (unbudgeted and fixed-budget arms), and ablations (the
fine budget grid, the Q4/Q6 quantisation contrast, the system-marker control arm).

**The one thing the handout asks for that we do not have:** *"You are required to detail all your
contributions in your reports which will determine your grade."* **Our README's team section is one
sentence. This needs to be a proper per-person breakdown.**

---

## 4. The three gaps — all now closed

### Gap 1 — Ethical Considerations *(required)* → **§9 of the paper**

The handout asks for it explicitly and says to be specific rather than generic:

> "Try to be a little specific and intentional in describing ethical concerns (e.g. more depth than
> 'there will be issues with user data privacy'), and especially around issues specific to your
> project."

**Written as §9, with content that is specific to this project:**

* **The concrete harm prevented is a wrong hardware decision.** A reasoning-only saving overstates the
  real one by up to **15.4×**; anyone sizing capacity from "97% fewer reasoning tokens" would provision
  for a workload that has not shrunk.
* **The opposite-direction risk, which is specific to a noise-floor paper**: publishing a **3.4–6.2%**
  floor invites reading per-question effects as unreal. We argue against that explicitly — a clairvoyant
  router is worth **+2.5 to +6.7** points and is a **Pareto improvement** — because a measurement
  caution misread as a negative result would be its own harm.
* **Generalisation beyond MATH500 at temperature 0.6 is a stated limitation, not a managed risk.**
* **Research integrity as practice**: nine conclusions changed, six verifiers recomputing every quoted
  number, and the toolkit that falsified our own published range.
* **What is absent, said so its absence is not read as an oversight**: no human subjects, no PII, no
  annotation, no training, small compute footprint.
* **One dual-use note**, with the boundary the tool itself states.

### Gap 2 — per-person contribution breakdown *(required for grading)* → **§10 of the paper**

Became a **§10 Contribution statement**, split by deliverable rather than by hours, with every item
checkable in the repository: infrastructure and remote execution plus the large-model runs for one
member; measurement design, analysis, verification scripts and writing for the other; joint decisions
listed separately; external resources cited.

### Gap 3 — References section *(required: "cite sources throughout … at least 5–10 papers")* →
**31 entries appended to the paper**

**26 works were cited inline by URL with no bibliography.** `scripts/resolve_refs.py` and
`resolve_refs_retry.py` resolved **all 31** to title, authors and year from arXiv — including the four
whose IDs had been mistyped in earlier drafts (**Inference Scaling Laws** 2408.00724, **Are More LLM
Calls** 2403.02419, **Large Language Monkeys** 2407.21787, and **Don't Use the CLT** 2503.01747) —
and `build_references.py` generates the section idempotently.


---

## 5. What OSC changes

The handout's own caution:

> "Your project probably should not revolve around needing to fine-tune large language models… Needing
> to train a model like this once is okay, but expecting to do it 10+ times and iterate on your results
> will prove challenging."

**This project never needed training and we declined it with a stated stopping rule**
([`TRAINING_LADDER.md`](../methods/training_ladder.md)). **OSC does not unlock a missing capability; it unlocks
the three measurements we could not finish**, all of which are currently reported as limitations:

| what | why it matters | currently |
| --- | --- | --- |
| **QwQ-32B's full budget grid** | the 25.8-point cross-scale inversion rests on **one** budget point; more budgets turn it from a magnitude into a shape | 170/720 records |
| **Qwen3.8-27B and QwQ-32B AIME** | our scale claims are MATH500-only; AIME would test the headroom result at scale | not run |
| **A model large enough to make the fine grid cheap** | the fine grid (eight budgets) is the measurement that decided the diagnostic, and it was affordable only because the 4B is fast | done at 4B only |

**The honest position: OSC converts limitations into results. It does not change any claim's status,
and nothing in the paper depends on it.**
