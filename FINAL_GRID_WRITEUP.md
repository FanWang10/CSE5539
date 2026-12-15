# Final-report grid: plan and results

*Written 2026-11-25 to 2026-11-27. Status: **all runs complete.** R1-7B: force, cap, unbudgeted and four
mechanism arms, plus a fifth arm with an 8,192-token answer cap. Qwen3-4B: force, cap, unbudgeted and the exit-plain arm. 4,200 traces in all, with no runner errors and no empty answers. Tables
come from `python scripts/final_grid_report.py` and are pasted here unedited.*

## Summary

1. **Forcing more thinking does not help.** Force runs every trace to the budget: 599/600 for R1-7B and 594/600 for Qwen3-4B. Yet it is never
   significantly better than capping. For R1-7B it is at or below cap at all five budgets. For Qwen3-4B the sign changes from budget to budget.
2. **The cap only binds from 512 to about 2048.** Above that, most traces finish before the cap, and accuracy
   matches the unbudgeted run.
3. **A smaller thinking budget makes the answer longer**, on both models and in both modes. The answer/think ratio rises from about 0.1–0.15
   unbudgeted to about 1.0 (R1-7B) and 1.4 (Qwen3-4B) at B=512.
4. **That extra answer text is real work, but the model can be told to skip it.** Cap the answer at 512 tokens and accuracy drops 11–12 points
   (p=0.004). A one-sentence "time is up, answer now" before `</think>` cuts R1-7B's answer length by 50–70% with no
   accuracy change (all p ≥ 0.77). On Qwen3-4B the same sentence also leaves accuracy intact (+1.7 and +4.2 points, n.s.) but shortens
   answers only 8–19%. Giving R1-7B's answer 8,192 tokens instead of 2,048 doubles it and gains nothing (+0.8 points pooled),
   so the text the exit sentence removes was not needed. Cutting at a paragraph break instead of mid-step does not help; at B=2048 it hurts (p=0.039).

## Why this grid exists

The TA's feedback on the mid-point report made three points:

1. The report is not self-contained.
2. Every budget run so far only capped thinking. A cap above the point where the model stops on its own
   changes nothing, so the large budgets measured the same thing several times. He suggested (a) forcing the
   model to think up to the budget, not just capping it, and (b) starting at 512 tokens or more.
3. The writing has AI-isms.

Points 1 and 3 are about the final report's writing. This grid answers point 2. Every new arm starts at 512 tokens.
Results below 512 from the earlier runs move to the appendix.

## What changed in the code

| change | where | what it does |
|---|---|---|
| client-side budgets | `scripts/forced_budget.py` | Thinking runs through `/v1/completions` with `</think>` as a stop string, so the client controls the budget on both llama.cpp and vLLM. The server itself runs unbudgeted. |
| `--budget-mode cap` | `scripts/run_experiment.py` | Think until the model closes `</think>` or until B tokens, whichever comes first. |
| `--budget-mode force` | same | Same as cap, except that if the model tries to close before B, the `</think>` is dropped, `\nWait` is appended, and the model continues (budget forcing, Muennighoff et al. 2025). Each trace stops after 32 Waits at most. |
| separate answer cap | `--answer-tokens 2048` | The answer gets its own limit, so a model cannot get around a small thinking budget by reasoning inside the answer. |
| per-trace checks | record fields | `think_end` (natural / budget / wait_limit / max_think_tokens), `waits`, `answer_truncated`, `empty_answer`. |
| grader fix | `scripts/grading.py` | Degree marks are stripped: `90^\circ` = `90`. Stored records were regraded by `scripts/regrade.py`, which changed only the records the fix explains. |
| local port | `CSE5539_LOCAL_PORT` | Windows reserves ports 1224–1323 on this machine, so the local llama-server now runs on 8090. |

Tests: `scripts/test_forced_budget.py` runs both engine shapes against a fake server and passes all 23 checks.

## Setup

- **Data:** MATH500, 120 questions stratified by level (24 per level), the same 120 in every arm.
- **Budgets:** B ∈ {512, 1024, 2048, 4096, 8192} thinking tokens.
- **Sampling:** temperature 0.6, seed 5539, one sample per question per budget. Force and cap share the seed, so a trace
  in the two arms is identical up to the first point where they differ: force's first Wait, or cap's cut.
- **Unbudgeted reference:** thinking up to 12,000 tokens, so that prompt + thinking + the 2,048-token answer
  fits the 16k context. 9/120 R1-7B traces and 8/120 Qwen3-4B traces reached that ceiling.
- **Hardware:** local RX 6700 XT, llama.cpp Vulkan, Q4_K_M GGUF, 16k context, f16 KV cache. The remote 5090 was
  offline on 11-25: it was not at its last address and no host on the LAN had its SSH key. Everything therefore
  ran locally, one arm after another.
- **Time:** R1-7B force took 9.8 GPU-hours of generation and cap 5.3; Qwen3-4B took 7.0 and 4.3. Force is slower because every trace
  runs to the full budget.

## R1-Distill-Qwen-7B

| arm | B | n | acc % | think | answer | answer/think | hit budget | waits | ans. truncated | empty |
|---|---|---|---|---|---|---|---|---|---|---|
| force | 512 | 120 | 78.3 | 512 | 517 | 1.01 | 100% | 0.17 | 6 | 0 |
| force | 1024 | 120 | 79.2 | 1,024 | 631 | 0.62 | 100% | 0.71 | 18 | 0 |
| force | 2048 | 120 | 84.2 | 2,048 | 573 | 0.28 | 99% | 2.48 | 13 | 0 |
| force | 4096 | 120 | 86.7 | 4,096 | 489 | 0.12 | 100% | 5.33 | 11 | 0 |
| force | 8192 | 120 | 87.5 | 8,192 | 396 | 0.05 | 100% | 7.55 | 4 | 0 |
| cap | 512 | 120 | 79.2 | 500 | 534 | 1.07 | 97% | 0.00 | 13 | 0 |
| cap | 1024 | 120 | 84.2 | 955 | 616 | 0.65 | 79% | 0.00 | 17 | 0 |
| cap | 2048 | 120 | 85.0 | 1,490 | 545 | 0.37 | 37% | 0.00 | 13 | 0 |
| cap | 4096 | 120 | 87.5 | 2,033 | 505 | 0.25 | 18% | 0.00 | 11 | 0 |
| cap | 8192 | 120 | 90.8 | 2,533 | 370 | 0.15 | 8% | 0.00 | 2 | 0 |
| unbudgeted | — | 120 | 90.8 | 3,086 | 351 | 0.11 | — | 0.00 | 1 | 0 |

Paired tests use exact McNemar on the same questions. Δ is the second arm minus the first, in percentage points. "+" counts
questions only the second arm got right, and "−" counts questions only the first got right.

| comparison | B | Δ acc | + | − | p |
|---|---|---|---|---|---|
| cap → force | 512 | −0.8 | 6 | 7 | 1.000 |
| cap → force | 1024 | −5.0 | 5 | 11 | 0.210 |
| cap → force | 2048 | −0.8 | 4 | 5 | 1.000 |
| cap → force | 4096 | −0.8 | 3 | 4 | 1.000 |
| cap → force | 8192 | −3.3 | 1 | 5 | 0.219 |
| unbudgeted → cap | 512 | −11.7 | 1 | 15 | 0.001 |
| unbudgeted → cap | 1024 | −6.7 | 1 | 9 | 0.021 |
| unbudgeted → cap | 2048 | −5.8 | 0 | 7 | 0.016 |
| unbudgeted → cap | 4096 | −3.3 | 0 | 4 | 0.125 |
| unbudgeted → cap | 8192 | +0.0 | 2 | 2 | 1.000 |

### What the R1-7B numbers say

1. **Forcing works mechanically.** In force mode, 599 of 600 traces ran to the full budget. The one exception, at B=2048, stopped
   with fewer than 8 tokens left, which is below the point where the client stops adding Waits. As B grows the model asks to stop more
   often: 0.17 Waits per trace at 512 and 7.6 at 8192. So the long force budgets really do make the model think longer, as the TA asked.
2. **Extra forced thinking does not buy accuracy.** At every budget force is at or below cap. No single difference is
   significant (n=120, smallest p=0.21), but all five point the same way. Taken together, forcing R1-7B past its own stopping
   point gives nothing and may cost a little.
3. **Cap stops binding above about 2,048 tokens.** The cap cuts 97% of traces at 512, 79% at 1024, 37% at 2048, 18% at 4096 and 8% at
   8192. Accuracy recovers in the same order. It is significantly below unbudgeted up to 2048 and no longer
   distinguishable from it at 4096 and above. The budgets that matter for R1-7B on MATH500 are therefore 512–2048. Above that
   the cap is mostly a ceiling the model never reaches, which is exactly the TA's point.
4. **Small budgets push work into the answer.** In both modes the answer gets longer as the thinking budget shrinks:
   about 520 answer tokens at B=512, against 351 unbudgeted, and the answer/think ratio rises from 0.11 to about 1.0. This is the
   answer-channel relocation from the mid-point report, now measured at B ≥ 512 and with no empty answers that could
   fake a small ratio.
5. **The answer cap costs some accuracy at small B.** 13–18 traces per budget hit the 2,048-token answer cap at
   B ≤ 2048, and most of those are graded wrong. So part of the small-budget loss comes from the answer limit, not from the
   thinking cut. The `anscap512` mechanism arm (below) tests how much.

## Mechanism arms (R1-7B, cap, B = 1024 and 2048)

*These arms were designed in a separate session ("项目中期报告反馈 (fork)", commit 61bdce0). Each changes one thing relative to the cap arm above, which is
the control. All four are complete. An exit sentence is added only when the budget ended the thinking (144/240 and 153/240
traces). Naturally closed traces are left alone. On average, the boundary cut backed off 17 tokens to reach a paragraph break.*

| arm | change |
|---|---|
| boundary | Cut at the last paragraph break before B, not mid-step. |
| exit-qwen | Before `</think>`, add Qwen3's documented wrap-up sentence when the budget ended the thinking. |
| exit-plain | Same position: a plain "time is up, answer now, don't re-derive" sentence. |
| anscap512 | Answer capped at 512 tokens instead of 2,048. |

| arm | B | acc % | think | answer | answer/think | ans. truncated | Δ vs cap | p |
|---|---|---|---|---|---|---|---|---|
| cap (control) | 1024 | 84.2 | 955 | 616 | 0.65 | 17 | — | — |
| boundary | 1024 | 80.8 | 937 | 681 | 0.73 | 19 | −3.3 | 0.388 |
| exit-qwen | 1024 | 85.0 | 951 | 320 | 0.34 | 3 | +0.8 | 1.000 |
| exit-plain | 1024 | 82.5 | 958 | 199 | 0.21 | 1 | −1.7 | 0.774 |
| anscap512 | 1024 | 72.5 | 963 | 310 | 0.32 | 38 | −11.7 | 0.004 |
| cap (control) | 2048 | 85.0 | 1,490 | 545 | 0.37 | 13 | — | — |
| boundary | 2048 | 78.3 | 1,544 | 647 | 0.42 | 22 | −6.7 | 0.039 |
| exit-qwen | 2048 | 85.8 | 1,556 | 380 | 0.24 | 5 | +0.8 | 1.000 |
| exit-plain | 2048 | 85.8 | 1,601 | 257 | 0.16 | 1 | +0.8 | 1.000 |
| anscap512 | 2048 | 74.2 | 1,496 | 314 | 0.21 | 31 | −10.8 | 0.004 |

### What the mechanism arms say

*A deeper breakdown is in `results/analysis/mechanism.md`, from `scripts/mechanism_analysis.py`, added by the same session. It covers what the relocated
answer text contains, a conserved-work slope against the unbudgeted run, and bootstrap CIs.*

1. **The work moved into the answer counts.** Cap the answer at 512 and 31–38 traces are cut off mid-answer. Accuracy
   drops about 11 points at both budgets, the only significant drops in the grid besides boundary at 2048. When the
   model is cut off mid-thought and left alone, it finishes the reasoning in the answer, and it needs room to do it.
2. **But the model doesn't need to do that work.** With one sentence telling it the time is up, answers shrink from 616 to 199–320 tokens at
   B=1024 and from 545 to 257–380 at B=2048. Answers that hit the 2,048 cap fall from 13–17 to 1–5. Accuracy stays where it was.
   So most of the relocated answer text is re-derivation that the final answer does not depend on. A model told to answer from
   what it already has does just as well. The plain sentence shortens answers more than Qwen3's official one, at the same accuracy.
3. **Where the cut lands does not explain the relocation.** Cutting at a paragraph break makes answers longer, not shorter, and
   at 2048 costs 6.7 points. A cut mid-step is not what pushes the model to keep reasoning in the answer, and the
   few tokens dropped to reach the break seem to cost more than a clean cut gains.
4. **Practical consequence:** a thinking budget should be paired with an exit sentence. Without it, the tokens saved in
   thinking come back in the answer. At B=1024, cap spends 955 + 616 = 1,571 tokens in total; cap + exit-plain spends 958 + 199 = 1,157,
   26% less, at the same accuracy. On Qwen3-4B the saving is much smaller (see "Exit sentence on Qwen3-4B" below).

### Letting the answer finish (R1-7B, answer cap 8,192)

*Run 11-27 as item 3b. It is the cap control with one change: the answer limit is 8,192 tokens instead of 2,048. It checks
an alternative reading of point 2. In the control, cut traces whose answer finished within 2,048 were 94% correct, while the 22% that
overran were almost all wrong. If the overrunning answers were real work that only needed room, a larger answer limit
should beat both the control and exit-plain. Analysis by the paper session: `results/analysis/mechanism.md`, commit 966c260.*

| arm | B | acc % | think | answer | total | ans. truncated | Δ vs cap | + | − | p |
|---|---|---|---|---|---|---|---|---|---|---|
| cap (control) | 1024 | 84.2 | 955 | 616 | 1,572 | 17 | — | | | — |
| anscap8192 | 1024 | 84.2 | 964 | 1,216 | 2,180 | 8 | +0.0 | 7 | 7 | 1.000 |
| exit-plain | 1024 | 82.5 | 958 | 199 | 1,157 | 1 | −1.7 | | | 0.774 |
| cap (control) | 2048 | 85.0 | 1,490 | 545 | 2,035 | 13 | — | | | — |
| anscap8192 | 2048 | 86.7 | 1,573 | 1,033 | 2,606 | 5 | +1.7 | 5 | 3 | 0.727 |
| exit-plain | 2048 | 85.8 | 1,601 | 257 | 1,858 | 1 | +0.8 | | | 1.000 |

1. **More room for the answer buys no accuracy.** Pooled over both budgets, Δacc against cap is +0.8 points [−2.9, +4.6]
   and against exit-plain +1.2 [−3.8, +6.2]. The answer roughly doubles and total tokens rise by 590 [+337, +884].
2. **Most overrunning answers finish, and finishing does not make them right.** Of the 152 cut traces, 139 now finish within
   8,192 and 88% of those are correct. The 13 that overrun even 8,192 get 1 right. The control's 94% for finished answers was a
   selection effect: the questions whose answers finished within 2,048 were the easier ones.
3. **So the exit sentence saves tokens at no measurable accuracy cost** on R1-7B. The reasoning that moves into the answer is
   mostly re-derivation that does not change the final answer, whether it is cut off (control), allowed to finish (this arm)
   or never written (exit-plain).

Thinking lengths differ by a few percent from the control (964 vs 955, 1,573 vs 1,490) although seed and settings match:
llama.cpp sampling on this GPU does not reproduce bit-for-bit across runs. The paired tests are therefore on the same questions,
not on identical thinking traces.

### Exit sentence on Qwen3-4B (cap, B = 1024 and 2048)

*Run 11-27 with the same settings as R1-7B's exit-plain arm: same 120 questions, seed, sentence, hard cut and 2,048-token
answer cap. The sentence was added in 180/240 traces (109 at 1024, 71 at 2048); the rest closed thinking on their own.*

| arm | B | acc % | think | answer | answer/think | ans. truncated | Δ vs cap | + | − | p |
|---|---|---|---|---|---|---|---|---|---|---|
| cap (control) | 1024 | 84.2 | 1,021 | 715 | 0.70 | 16 | — | | | — |
| exit-plain | 1024 | 85.8 | 1,012 | 581 | 0.57 | 5 | +1.7 | 8 | 6 | 0.791 |
| cap (control) | 2048 | 85.0 | 1,776 | 649 | 0.37 | 9 | — | | | — |
| exit-plain | 2048 | 89.2 | 1,776 | 597 | 0.34 | 5 | +4.2 | 6 | 1 | 0.125 |

Restricted to the questions where the control's thinking was cut by the budget, which is where the sentence acts:

| model | B | cut traces | answer, cap | answer, exit-plain | change | acc cap → exit |
|---|---|---|---|---|---|---|
| R1-7B | 1024 | 95 | 715 | 206 | −71% | 81% → 79% |
| R1-7B | 2048 | 44 | 990 | 290 | −71% | 66% → 70% |
| Qwen3-4B | 1024 | 116 | 729 | 591 | −19% | 84% → 85% |
| Qwen3-4B | 2048 | 73 | 842 | 741 | −12% | 78% → 85% |

1. **Accuracy holds on both models.** Neither difference is significant. On Qwen3-4B both point up, and answers that hit the
   2,048 cap fall from 16 to 5 and from 9 to 5.
2. **The length saving does not transfer.** R1-7B drops about 70% of its post-cut answer; Qwen3-4B drops 12–19%. Qwen3-4B
   keeps writing a full worked solution in the answer even when told the time is up. Its unbudgeted answers are already
   long (570 tokens against R1-7B's 351), so much of that text is its normal answer style, not relocated reasoning that
   the sentence can switch off.
3. **So "pair a budget with an exit sentence" is safe but its payoff depends on the model.** At B=1024 Qwen3-4B spends
   1,736 tokens in total under cap and 1,593 with the sentence, 8% less, against 26% for R1-7B.

## Qwen3-4B

| arm | B | n | acc % | think | answer | answer/think | hit budget | waits | ans. truncated | empty |
|---|---|---|---|---|---|---|---|---|---|---|
| force | 512 | 120 | 85.0 | 512 | 710 | 1.39 | 100% | 0.00 | 14 | 0 |
| force | 1024 | 120 | 83.3 | 1,024 | 730 | 0.71 | 100% | 0.07 | 17 | 0 |
| force | 2048 | 120 | 89.2 | 2,048 | 651 | 0.32 | 98% | 2.48 | 9 | 0 |
| force | 4096 | 120 | 87.5 | 4,096 | 590 | 0.14 | 98% | 10.45 | 5 | 0 |
| force | 8192 | 120 | 88.3 | 8,187 | 537 | 0.07 | 99% | 17.90 | 0 | 0 |
| cap | 512 | 120 | 84.2 | 512 | 700 | 1.37 | 100% | 0.00 | 13 | 0 |
| cap | 1024 | 120 | 84.2 | 1,021 | 715 | 0.70 | 97% | 0.00 | 16 | 0 |
| cap | 2048 | 120 | 85.0 | 1,776 | 649 | 0.37 | 61% | 0.00 | 9 | 0 |
| cap | 4096 | 120 | 90.0 | 2,611 | 594 | 0.23 | 24% | 0.00 | 3 | 0 |
| cap | 8192 | 120 | 91.7 | 3,331 | 573 | 0.17 | 12% | 0.00 | 1 | 0 |
| unbudgeted | — | 120 | 89.2 | 3,777 | 570 | 0.15 | — | 0.00 | 3 | 0 |

| comparison | B | Δ acc | + | − | p |
|---|---|---|---|---|---|
| cap → force | 512 | +0.8 | 8 | 7 | 1.000 |
| cap → force | 1024 | −0.8 | 5 | 6 | 1.000 |
| cap → force | 2048 | +4.2 | 7 | 2 | 0.180 |
| cap → force | 4096 | −2.5 | 2 | 5 | 0.453 |
| cap → force | 8192 | −3.3 | 0 | 4 | 0.125 |
| unbudgeted → cap | 512 | −5.0 | 2 | 8 | 0.109 |
| unbudgeted → cap | 1024 | −5.0 | 3 | 9 | 0.146 |
| unbudgeted → cap | 2048 | −4.2 | 2 | 7 | 0.180 |
| unbudgeted → cap | 4096 | +0.8 | 3 | 2 | 1.000 |
| unbudgeted → cap | 8192 | +2.5 | 4 | 1 | 0.375 |

The force arm's `think_end` counts over 600 traces: 594 budget, 5 natural (fewer than 8 tokens left) and 1 wait_limit (32 Waits). Generation
time was 7.0 h for force, 4.3 h for cap and 1.6 h for the unbudgeted run.

### What the Qwen3-4B numbers say

1. **Forcing again does nothing reliable.** The difference from cap swings between +4.2 and −3.3 points and none is significant. The two
   largest budgets lean negative, as with R1-7B. Qwen3-4B resists forcing harder than R1-7B: at 8192 it tries to stop 17.9
   times per trace, against 7.6 for R1-7B.
2. **The cap binds slightly longer.** Qwen3-4B thinks longer when unbudgeted (3,777 vs 3,086 tokens), so 61% of traces still hit the cap
   at 2048, against 37% for R1-7B. Accuracy matches unbudgeted from 4096 up.
3. **Budget costs Qwen3-4B less accuracy.** At 512 it is 5 points below unbudgeted (p=0.11), against 11.7 for R1-7B (p=0.001).
4. **Answer relocation is stronger.** At B=512 the answer is 1.4× as long as the thinking (710 vs 512 tokens). Qwen3-4B's
   unbudgeted answers are also longer to begin with (570 vs 351). Of the mechanism arms, only exit-plain was run on Qwen3-4B
   (section above): accuracy holds, but answers shrink far less than on R1-7B.

## What this means for the final report

- **The TA's question has a direct answer.** On both models, forcing more thinking than the model wants does not raise MATH500
  accuracy. The informative range is 512–2048, where the cap actually binds. That range is the paper's main grid; B < 512 from
  the earlier runs goes to the appendix.
- **Main thread:** cutting thinking moves work into the answer. That work is needed if the model is left to do it
  (answer cap −11 points), and largely avoidable if the model is told to stop (exit sentence: same accuracy on both models;
  answers 50–70% shorter on R1-7B, only 8–19% on Qwen3-4B). An exit sentence costs nothing in accuracy, but how much it
  saves depends on the model.
- **Negative results to report as such:** forcing (both models) and paragraph-boundary cuts (R1-7B).
- **Limits to state:** one dataset, 120 questions per cell, one sample, Q4 quantization. The full set of mechanism arms covers one
  model at two budgets; only exit-plain was repeated on Qwen3-4B.

## Caveats

- 120 questions per budget and one sample each. Differences under about 5 points are not resolvable
  per budget. The consistent sign across budgets is the stronger evidence.
- The grader is conservative: there is no symbolic equivalence, so an equivalent answer written differently can be marked wrong.
  This lowers accuracy on the hardest questions in every arm alike.
- The unbudgeted reference caps thinking at 12,000 tokens; 9/120 (R1-7B) and 8/120 (Qwen3-4B) traces hit that ceiling. It is
  "unbudgeted within a 16k context", not truly unlimited.
- The client counts tokens from each call's `usage` plus the tokenized Wait text. Where segments are re-joined, the count can
  be off by about one token.
- Q4_K_M quantization on a consumer GPU. Absolute accuracy is somewhat below published full-precision numbers.

## Reproduce

```
# R1-7B: force, then cap, then unbudgeted
CSE5539_LOCAL_PORT=8090 python scripts/run_experiment.py --mode fixed --budget-mode force \
  --model r1-distill-7b --dataset math500 --limit 120 --budgets 512,1024,2048,4096,8192 \
  --output results/final-force-r1-7b-math500 --resume
bash scripts/queue_final_r1.sh          # cap grid + unbudgeted reference
bash scripts/queue_interventions_r1.sh  # mechanism arms, then hands over to:
bash scripts/queue_final_qwen3.sh       # Qwen3-4B smoke gate, force, cap, unbudgeted
python scripts/final_grid_report.py     # all tables in this file
```

## Run log

| when (EST) | event |
|---|---|
| 11-24 23:38 | R1-7B force grid started |
| 11-25 09:28 | force done (600 records, 0 errors); cap started |
| 11-25 14:47 | cap done (600, 0 errors); unbudgeted started |
| 11-25 16:37 | unbudgeted done (120, 0 errors); mechanism arms started |
| 11-25 16:38 | A duplicate Qwen3 queue started by this session raced the mechanism queue for port 8090. The runner's guard refused a second server, the duplicate stopped, and its smoke folder was deleted. |
| 11-25 18:38 | boundary arm done |
| 11-25 20:19 / 21:54 / 23:32 | exit-qwen, exit-plain, anscap512 done |
| 11-25 23:33 | Qwen3-4B smoke gate passed (3/3 ran to budget, no empty answers); force grid started |
| 11-26 06:34 | Qwen3-4B force done (600, 0 errors) |
| 11-26 10:56 | Qwen3-4B cap done (600, 0 errors) |
| 11-26 12:33 | Qwen3-4B unbudgeted done (120, 0 errors); all queues finished |
| 11-27 00:17 | Qwen3-4B exit-plain done (240, 0 errors); R1-7B answer-cap-8192 arm queued next |
| 11-27 | R1-7B anscap8192 done (240, 0 errors); analysed by the paper session (966c260) |
