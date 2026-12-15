# Three ways to treat overthinking, and what each does to the cost

*Added 2026-11-02. Triggered by two public techniques that attack the same pathology this project studies from a
different direction: weight-space editing (Takehi, Teoh, Zhang & Khattab 2026) and activation steering
(neuron-level recipes circulating on the same timeline). Neither measures cost accounting. **That is the gap
this document fills, and it is the first time this project has a regime in which our correction should be a
no-op for a reason other than "the budget was on the total".***

---

## The pathology is the same

Our proposal's motivating observation was that the primary model *"consumed the entire 4096 token budget
without giving any answer under four different system prompts."* Qwen's own model card for Qwen3.5-0.8B warns
about **thinking loops**, and the weight-space work reports that **85 of the model's first 96 practice answers
ran to the 32,768-token limit**. Same failure: the model does not stop, and the tokens buy nothing.

**Three interventions on that failure, and they are not equivalent on the cost axis:**

| intervention | how it stops the thinking | where the work ends up | λ | measured overstatement |
| --- | --- | --- | --- | --- |
| **Cap the thinking channel** (this project's subject) | forces a commit while the model still wants to reason | **relocated into the answer channel** | **21.5–61.5** | **2.1–15.4×** |
| **Train to a total-length objective** (L1-Exact) | the model learns to be short everywhere | **removed** | 0.085–0.200 | **1.00×** |
| **Edit the weights to remove the loop** (Takehi et al.) | the loop direction is subtracted, so it does not occur | **removed** | to measure | to measure |
| **Steer activations at inference** (neuron recipes) | behaviour is pinned without touching weights | to measure | to measure | to measure |

**Read the first two rows as the range our correction already spans**: a cap leaves the work in place and moves
it, so a reasoning-token saving is not a cost saving; a total-length objective genuinely removes output, so the
same reasoning-token saving *is* the total saving.

## What the weight-space result already implies, from its own published numbers

Takehi et al. report, for Qwen3.5-0.8B on MATH-500 at 32,768 tokens:

| | MATH-500 | hit the token limit |
| --- | --- | --- |
| base | 7.9% | **93.0%** |
| edited (50 forward passes) | **48.1%** | **33.1%** |

**The "hit the token limit" column is a coarse TOTAL-output statistic**, and it fell by **59.9 percentage
points**. That is direct evidence the edit reduced total output substantially — **which is exactly what a
thinking-channel cap does not do.** In our own arms, moving the thinking budget across its entire usable range
moves total output only between 1,914 and 3,378 tokens (7B) and between 2,907 and 4,344 (QwQ-32B), while the
reasoning channel is cut by 96–98%.

**So the two interventions are already distinguishable from their published summary, without our running
anything.** What their report cannot settle is *where* the saved tokens came from, because they do not report
the two channels — the same disclosure gap this project argues against elsewhere.

## The prediction we can test on the released artefact

The edited model is public (`RikiyaT/Qwen3.5-0.8B-weight-space-programming`, an Apache-2.0 duplicate of the
`ML-Intern-lab` original). That makes a controlled test possible on one model, one benchmark, one decoding
configuration, with the only difference being 131,072 of 0.8 billion weights (0.016%):

> **If the relocation is caused by *suppressing* reasoning the model still wants to do, and not by overthinking
> itself, then removing the loop in weight space should leave λ near its unbudgeted value and should reduce
> total output — whereas capping the same model will inflate λ.**

**Three outcomes are all informative:**

1. **λ stays low and the cap-hit rate falls** → the problem is the intervention, not the pathology. This is the
   reading the theory predicts, and it turns our correction into a *design guide*: prefer interventions that
   remove the loop over interventions that truncate it.
2. **λ inflates anyway** → relocation survives even when the work is removed, which would mean the two-channel
   accounting is more fundamental than we claimed and the cap is not the cause.
3. **The edited model cannot be served / does not reproduce** → reported as such; the field's own artefact then
   fails reproduction, which is a separate finding.

## What we would report

For both checkpoints, on MATH-500 at n=120, temperature 0.6, thinking on, 32,768-token cap:

- accuracy, as a reproduction check against their 7.9% → 48.1%;
- **mean reasoning tokens and mean answer tokens separately** — the pair nobody reports;
- **λ = answer/reasoning**, compared across checkpoints and against the unbudgeted value on our other models;
- the share of traces that hit the cap, as the bridge to their published table.

**The point of the exercise is not to grade their result.** It is that **an intervention which removes work and
an intervention which moves work look identical in an accuracy table and opposite in a two-channel one** — and
the field is currently moving toward the first kind without the accounting that distinguishes them.

## Limits, stated up front

- **One model at 0.8B.** It is chosen because it is the released artefact, not because it is representative. A
  0.8B model's channel behaviour need not transfer to 32B.
- **Their accuracy is an average over several samples per problem** (16 on AMC23, 4 on MATH-500); a single-sample
  arm at n=120 will not reproduce 48.1% exactly and will be compared as a trend, not a point.
- **The edit is theirs, not ours.** We are measuring a released artefact, so any error in it is inherited.
- **Activation steering remains unmeasured.** The neuron recipes in circulation are for a different model size
  and are not released as code, so that regime is left as future work rather than claimed.

---

## MEASURED, 2026-11-09 — and the result embarrasses our own diagnostic

Both arms ran to completion on OSC (jobs 16377849 / 16377850), 120 of 120 questions each, zero failures, after
ten submissions that failed on infrastructure rather than science. Non-streaming requests, each channel counted
exactly through vLLM's `/tokenize`. Temperature 0.6, one sample per question, `max_tokens` 8192.

| checkpoint | reasoning/trace (mean) | reasoning median | answer/trace | **answer characters, all 120** | λ | finished with `stop` |
| --- | --- | --- | --- | --- | --- | --- |
| base | 2,837 | 915 | **0** | **0** | **0.000** | 90/120 |
| edited | 3,202 | 868 | 9 | **2,784** | **0.003** | 83/120 |

**Both checkpoints think and then answer essentially nothing.** The base model produced **zero characters of
answer across all 120 questions**; the edited model produced 2,784 characters in total, about 23 per question.
Between a quarter and a third of traces hit the 8,192 cap; the rest ended with `stop` after a median of ~900
reasoning tokens that never became an answer.

**So the prediction was confirmed in the letter and refuted in spirit.** The table above predicted that removing
the loop would leave λ near its unbudgeted value, and it did: **λ = 0.003 against the cap's 21.5–61.5, a factor
of about seven thousand.** But not because the work was saved — because **there was no answer channel for it to
move into.**

**And that is a hole in the diagnostic this project spent five sections building.** The correction
`total = reasoning × (1 + λ)` and the falsification test `λ₁ < (1 + λ₀)/(1 − S_r) − 1` both assume the answer
channel exists. **When it is empty, λ ≈ 0 and every one of our tests reports the best possible outcome** — no
relocation, saving fully real, claim survives. A deployment reading only λ would conclude the intervention
succeeded while producing nothing.

**Every λ-based claim therefore needs a companion check that the model answered at all**, and we did not have
one. It is now recorded here, and the next measurement of this kind reports three numbers rather than two:
reasoning length, answer length, and the share of traces with no answer.

**What this does and does not say about the published result.** It does **not** refute Takehi et al.: they
report 32,768 tokens and four to sixteen samples per problem, and this arm used 8,192 and one. **A weaker
protocol producing a weaker outcome is expected.** What it establishes is narrower and still useful: on a
single-sample 8k budget the released artefact does not separate from its base checkpoint on either channel, and
the pathology both share is not the loop but the missing answer.

**A follow-up that would settle it, and is not done here:** rerun both arms at 32,768 tokens with four samples
per question, grade with the project's own grader rather than exact string match, and report the three numbers
above. That is a bounded job; it was stopped here because the mid-point report does not depend on it.
