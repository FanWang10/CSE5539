# Final presentation: Q&A prep

*Updated 2026-12-06 for full coverage. Every number is from `Final_Report_tex/main.tex` (the section is given in
brackets). The answers are short enough to say aloud. ⚠ marks what not to claim.*

## Numbers to know by heart

| What                                           | Number                                                                                                   |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Setup                                          | 2 models × 120 MATH500 questions (24 per level), budgets 512–8192, 4,200 traces, 1 sample per question |
| Unbudgeted accuracy                            | R1-7B 90.8%, Qwen3-4B 89.2%                                                                              |
| Answer grows when capped (R1-7B, B=1024)       | 351 → 616 tokens                                                                                        |
| Thinking saving vs total saving (same setting) | 69% vs 54%                                                                                               |
| Answer tokens per removed thinking token       | R1-7B 0.13, Qwen3-4B 0.06                                                                                |
| Exit sentence, total saving at B=1024          | R1-7B 26%, Qwen3-4B 8%                                                                                   |
| Exit sentence, accuracy (both budgets pooled)  | R1-7B −0.4 [−5.0, +4.2]; Qwen3-4B +2.9 [−0.4, +6.7]                                                   |
| Answer limit 8192 vs 2048                      | +0.8 points [−2.9, +4.6], 590 more tokens per question                                                  |
| Answer limit 512 vs 2048                       | −11.7 and −10.8 points (p = 0.004)                                                                     |
| Noise floor                                    | 3.4–6.2% of questions flip between two samples; re-runs differ by 1.7–3.3 points                       |
| Oracle allocator                               | +2.5–6.7 points over the best fixed budget; predictor recovers 0–9% of it                              |

---

## A. The big picture

**A1. What is your project in one sentence?**

> We measured what a thinking budget really saves. When thinking is cut, the model keeps reasoning in its answer, so
> the saving is smaller than it looks. One sentence telling the model to answer now removes that extra text with no
> measurable accuracy loss.

**A2. What is new here, compared with prior work?**

> Three things. A paired force-vs-cap comparison on the same questions. Counting thinking and answer tokens separately,
> which shows the relocation. And an intervention, the exit sentence, that needs no training. [§1, §2]

**A3. Why does this matter in practice?**

> Budget papers and serving systems usually report the thinking budget. If you count only thinking tokens you overstate
> the saving: at 512–2048 tokens, by 9 to 15 points on both models. [§4.2]

**A4. Is this a positive or a negative result?**

> Both. Negative: forcing doesn't help, and per-question allocation isn't worth building on MATH500. Positive: we
> explain where the saving goes and give a cheap fix that saves 26% of total tokens on R1-7B.

**A5. Who did what?**

> ⚠ Agree this with Fan before the talk, in the same words as the report's contribution statement.
> John: Idea, framework, code, report writeup.
> Fan: Experiment setup, code, report writeup, pre.

## B. Motivation and how the project changed

**B1. Your proposal was adaptive per-question budgets. Why did you change direction?**

> We measured the best case before building it. An oracle that knows the right budget for each question gains only
> 2.5–6.7 accuracy points over the best fixed budget, about the size of run-to-run noise. So we turned to the question
> underneath: what does a budget save in the first place? [Appendix C]

**B2. The oracle saves many more tokens, though. Why not chase that?**

> Its token gain is 1.2–2.5 times the cap's own saving, but nothing available before answering predicts which budget a
> question needs. Difficulty level, prompt length, time to first token, mean log-probability and step entropy each
> separate the questions by less than one standard deviation, and a cross-validated logistic regression recovers 0–9%
> of the oracle's gain. [Appendix C]

**B3. Could the model choose its own budget?**

> Not without training. We asked it in the prompt in five setups. It ignored the format (0 of 13 and 0 of 20 parsed),
> copied the example's number, or always gave the same value. The one setup that produced budgets got 50.0% at 5,668
> tokens, against 91.7% at 3,393 for a fixed budget of 256. [Appendix C]

**B4. Isn't dropping the main idea a failure?**

> We decided on evidence, not because something broke: the measured ceiling was inside the noise. The report keeps
> that analysis in the appendix as a negative result.

**B5. What did the mid-point results show?**

> Smaller budgets (64–512) with a server-enforced budget and an essentially unlimited answer. The same relocation
> appeared at a larger scale: at a 128-token budget, 94% of R1-7B's output was answer tokens, against 10% unbudgeted.
> [Appendix B]

**B6. Why do the final budgets start at 512?**

> Below 512 the cap cuts every trace, so force and cap become the same and the comparison is empty. [Appendix B]

## C. Related work

**C1. How is this different from s1?**

> s1 introduced budget forcing, the "Wait" trick. We use the same mechanism, compare it against a plain cap on the
> same questions, and count the answer too. [§2]

**C2. How is this different from L1 or Elastic Reasoning?**

> Both train the model. L1's budget covers the whole output, so its answers stay short. Elastic Reasoning trains the
> model to answer well from cut thinking. We train nothing and change only what the model sees at the cut. [§2]

**C3. Where does the exit sentence come from?**

> The Qwen3 technical report, §4.3, stops thinking at a budget with a stop-thinking instruction. We test that sentence
> and a plainer one we wrote, on R1-7B, which was never trained with it. [§2, §3.2]

**C4. Is your finding consistent with other work?**

> Yes. Nie et al. find that when thinking and answer share one limit, a non-thinking mode matches thinking mode up to
> 2048 tokens; Ma et al. find R1-distilled models stay accurate with thinking skipped. Both say much of the thinking on
> these benchmarks can be cut. [§2]

**C5. Anyone else on measuring cost?**

> Zhang et al. recommend reporting the budget and the realized cost together; we add the split between thinking and
> answer. Kaiser et al. argue visible tokens understate compute; we study the opposite error, overstating the saving.
> [§2]

## D. Method design

**D1. Define cap and force precisely.**

> Cap: generate thinking until the model writes `</think>` or reaches B tokens. Force: same, but if the model writes
> `</think>` early we delete it, append "Wait" and continue; we stop after 32 Waits or when fewer than 8 budget tokens
> remain. Either way we then close the thinking and generate the answer. [§3.1]

**D2. Why a separate answer limit of 2048?**

> Otherwise a small budget can be escaped by reasoning without bound in the answer. It also lets us vary the answer room
> by itself. [§3.1]

**D3. Doesn't the 2048 limit itself cause wrong answers?**

> Sometimes: 18% of cut traces at B=1024 run past it. That's why we ran the 8192 condition. With room to finish, almost
> all answers finish and accuracy goes up only 0.8 points. [§4.2, §4.3]

**D4. Why do the interventions act only on cut traces?**

> Traces that finish on their own aren't affected by the budget. Leaving them alone keeps each intervention a single
> change. [§3.2]

**D5. What exactly is the exit sentence?**

> Plain version: "Time is up. I will not re-check or re-derive anything. I will write the final answer now." Qwen3
> version: "Considering the limited time by the user, I have to give the solution based on the thinking directly now."
> [§3.2]

**D6. What is the paragraph-boundary cut?**

> Instead of cutting mid-sentence, back off to the last paragraph break if it's within 128 tokens. The median back-off
> was 19 tokens at B=1024 and 23 at 2048. [§3.2]

**D7. Why run the interventions only at B = 1024 and 2048?**

> That's where the cap cuts most traces but accuracy is still close to unbudgeted, so there is something to change and
> something to lose. [§3.4]

**D8. How do you turn thinking savings into total savings?**

> With λ = answer ÷ thinking tokens, before (λ₀) and after (λ₁) the budget: S_total = 1 − (1 − S_r)(1 + λ₁)/(1 + λ₀).
> It equals the thinking saving only if λ stays the same. [§3.3]

**D9. Why MATH500, and why 120 questions?**

> Compute: everything ran on one consumer GPU, and the final experiments alone are 4,200 traces. MATH500 has five
> difficulty levels, so we took 24 from each, the same 120 in every condition, which makes every comparison paired.
> [§3.4]

**D10. Why temperature 0.6 and only one sample?**

> Sampling at 0.6 with a fixed seed, one sample per question, is what nearly every budget table does, ours included. We measured what that costs in noise: 3.4–6.2% of questions flip between two samples. [§3.4, Appendix C]

**D11. Why these two models?**

> Two families of open reasoning models small enough for one GPU: an R1 distillation, and Qwen3, whose technical report
> introduced the stop-thinking sentence. That lets us test the sentence both inside and outside the family it came
> from. [§3.4]

## E. Implementation

**E1. Why not use the server's budget option?**

> llama.cpp's `--reasoning-budget` and vLLM's `thinking_token_budget` are only a ceiling inside the server: they can't
> force longer thinking and don't limit the answer. So we run the budget in the client, through the text-completion
> endpoint with `</think>` as a stop string. [§3.1]

**E2. How do you count tokens?**

> From the server's per-call usage field, plus the tokenized length of each inserted "Wait". Thinking and answer are
> counted separately and exactly, up to about one token where segments join. [§3.1]

**E3. What hardware and software?**

> Both models as 4-bit Q4_K_M GGUF files on llama.cpp (Vulkan), one consumer GPU, 16k context. [§3.4]

**E4. What does "unbudgeted" mean exactly?**

> Think until the model stops, capped at 12,000 tokens so the answer still fits in the context. That limit is hit by
> 9 of 120 R1-7B traces and 8 of 120 Qwen3-4B traces. [§3.4]

**E5. How is correctness graded?**

> The last `\boxed{}` answer must match the reference after normalization (spacing, `\frac` forms, degree signs) or be
> numerically equal, including equal fractions. There's no symbolic equivalence check, so the grader is conservative
> in the same way in every condition. [§3.4]

**E6. Did the grader change during the project?**

> Yes, once, on 11/24: it now recognizes degree units. Every earlier record was regraded, and the report's numbers all
> use the new grader.

**E7. How do you know your numbers are right?**

> Every trace is stored, and the tables and figures are generated by scripts from those records. A set of check scripts
> re-derives the report's numbers from the records; they all pass. [Ethics and Reproducibility]

**E8. Were there failed or missing runs?**

> No: 4,200 traces, no runner errors, no empty answers. [§3.4]

## F. Statistics

**F1. 120 questions per setting. Is anything significant?**

> Two effects survive a Holm correction: the cap's loss on R1-7B at B=512, and the 512-token answer limit's loss at both
> budgets. Everything else we report as "no difference", supported by confidence intervals rather than p-values. [§5]

**F2. Which tests do you use?**

> An exact McNemar test for accuracy, since the same questions are in both conditions. A question-level paired
> bootstrap with 2,000 resamples for token differences. [§3.4]

**F3. How many tests did you run?**

> 32 paired accuracy tests: 10 force vs cap, 10 cap vs unbudgeted, 10 interventions on R1-7B, 2 on Qwen3-4B. At α = 0.05
> about 1.6 would be significant by chance. [§5]

**F4. "No measurable change" isn't "no change". Can you rule out a 3-point loss?**

> No. R1-7B's exit sentence is −0.4 points, 95% interval [−5.0, +4.2]: that rules out losses above about 5 points, not
> 2–3. Detecting that would need several times more questions. [§4.3]

**F5. What is a single cell's uncertainty in Table 1?**

> With 120 questions, about ±5–7 points (Wilson). [Table 1 caption]

**F6. The paragraph cut had p = 0.039. Why not call it worse?**

> It's one of ten intervention comparisons and doesn't survive the correction. It also doesn't shorten the answers, so
> we report "no improvement". [§4.3]

**F7. The cap's losses at 1024 and 2048 don't survive Holm. Why do you still mention them?**

> They follow the same trend as the 512 result, and individually they are p = 0.021 and 0.016. We present them as a
> trend, not as separate findings. [§4.1, §5]

## G. Q1: force vs cap

**G1. What exactly did you find?**

> Forcing is never significantly better than capping. On R1-7B force is at or below cap at all five budgets, by 0.8 to
> 5.0 points. On Qwen3-4B the sign changes, from +4.2 at 2048 to −3.3 at 8192. Smallest p = 0.18. [§4.1]

**G2. Did force actually make the model think longer?**

> Yes: 599 of 600 R1-7B traces and 594 of 600 Qwen3-4B traces thought for the full budget. At B=8192, R1-7B tried to
> stop 7.6 times per trace on average, Qwen3-4B 17.9 times. [§4.1]

**G3. Why doesn't forcing help?**

> Our interpretation: on MATH500 these models stop at about the point where more thinking stops helping. Forced extra
> thinking leaves both answer length and accuracy about where they were: the answer changes by 0.004 tokens per extra
> thinking token. [§4.2, §5]
> ⚠ Don't say "Wait makes the model overturn correct answers"; we didn't analyze that.

**G4. Is force worse than cap?**

> ⚠ Don't claim it. On R1-7B all five point the same way, but none is significant. Say "not better, possibly slightly
> worse on R1-7B".

**G5. Where does a cap actually matter?**

> Only between about 512 and 2048. On R1-7B the cap cuts 97% of traces at 512 and 8% at 8192. Accuracy is
> significantly below unbudgeted up to 2048 (by 11.7, 6.7 and 5.8 points) and indistinguishable above. [§4.1]

**G6. Qwen3-4B's cap still cuts 61% at 2048. Why is its loss smaller?**

> Qwen3-4B thinks longer when unbudgeted (3,777 vs 3,086 tokens), so the cap cuts more, but its losses are smaller and
> never significant: at most 5.0 points, p ≥ 0.10. [§4.1]

## H. Q2: relocation into the answer

**H1. What does "relocation" mean?**

> When the cap cuts the thinking, the answer gets longer and reads like continued thinking. R1-7B's answer grows from
> 351 tokens unbudgeted to 534 at B=512; at B=1024, cut traces average 715 answer tokens against 243 for uncut ones.
> [§4.2]

**H2. How do you know it's reasoning, not just a longer write-up?**

> 36% of the cut traces' answers contain reasoning transitions like "Wait", "Actually", "Let me check", against none of
> the uncut answers. Many restart the solution in numbered steps. [§4.2]

**H3. How much of the removed thinking comes back?**

> About one answer token for every eight thinking tokens removed: a slope of 0.13 over 222 question pairs on R1-7B, 0.06
> over 297 on Qwen3-4B. The model does not redo the removed thinking in full. [§4.2]

**H4. So does a budget save tokens or not?**

> It does, about half the total at 1024–2048: 41–72% across budgets. But the thinking-token saving overstates it by
> 9–15 points. [§4.2]

**H5. Could the long answers be confusion, the model restarting?**

> Inconclusive. Our restart pattern also matches 47% of uncut answers, so it doesn't separate the two. [§5]

**H6. Could they be loops?**

> No. No answer that overran the limit has more than 30% repeated 4-grams. [§5]

## I. Q3: interventions

**I1. Does the relocated text help accuracy?**

> No. Giving the answer 8,192 tokens lets almost every answer finish, but accuracy changes by +0.8 points
> [−2.9, +4.6], at 590 more tokens per question. [§4.3]

**I2. Then why does a 512 answer limit hurt so much?**

> Answers get cut before they state a result: 38% of cut traces at B=1024 hit the limit. That's −11.7 and −10.8 points
> relative to the cap alone, the clearest effect in the study. [§4.3]
> ⚠ Say "relative to the cap alone"; against unbudgeted it's 16–18 points.

**I3. Among cut traces, answers that finish are 94% correct and those that overrun 13%. Doesn't length help?**

> That's selection bias: answers that finish belong to easier questions. With 8192 tokens almost all finish, but the
> finished ones drop to 88% correct, and the 13 that overrun even 8192 are almost all wrong. [§4.3]

**I4. What does the exit sentence do?**

> R1-7B's answers shrink from 616 to 199 tokens at B=1024 and from 545 to 257 at 2048. On cut traces, reasoning
> transitions fall from 36% to 3%, and overruns from 30 of 139 to 2 of 153. Pooled, it saves 296 tokens per question
> [−414, −180]. [§4.3]

**I5. Isn't it just making the model skip checking?**

> In the samples we read, the short answers state in one or two sentences the result the model had already reached in
> its thinking. And more room for the answer doesn't raise accuracy, so there's little to lose. [§4.3]

**I6. Which wording works better?**

> The plain one saves more at the same accuracy. At B=1024 the Qwen3 wording gives 320 answer tokens, the plain one 199.
> [Table 3]

**I7. Does it work on hard questions?**

> It shortens answers most there. At MATH level 5, R1-7B's answer falls from 1,134 to 278 tokens and accuracy moves from
> 65% to 62%, but with 48 traces the interval is about ±12 points. [§4.3]

**I8. Why do you think it works?**

> Our interpretation: a hard cut gives the model no signal to stop, so it keeps working in the answer; the sentence
> supplies that signal. [§5]
> ⚠ "Our interpretation", not a tested mechanism.

**I9. What's the total saving with the exit sentence?**

> At B=1024, R1-7B's total saving against unbudgeted goes from 54% to 66%; against the cap alone that's 26% (1,572 →
> 1,158 tokens). [Table 2, Table 3]

**I10. Paragraph cut?**

> Didn't help: answers weren't shorter (681 and 647 vs 616 and 545), and accuracy was lower at both budgets, but not
> significantly after correction. [§4.3]

## J. The second model and generality

**J1. Why does Qwen3-4B save only 8%?**

> Its unbudgeted answers are already long (570 tokens vs 351), and its cut answers contain reasoning transitions at
> about the same rate as its normal ones (about 20% vs 12%). So most of its answer is a worked solution it writes anyway,
> and the sentence has less to remove. On cut traces its answer shrinks 12–19%, against 71% on R1-7B. [§4.3]
> ⚠ "This suggests"; not tested directly.

**J2. Does the exit sentence hurt Qwen3-4B?**

> No: +1.7 at B=1024 (p = 0.79), +4.2 at 2048 (p = 0.13), pooled +2.9 [−0.4, +6.7], p = 0.19. [§4.3]

**J3. The sentence comes from the Qwen3 report. Doesn't that confound things?**

> The Qwen3 report says the ability to answer from cut thinking emerged from its mixed thinking/non-thinking training,
> not from training on the sentence. The sentence is safe on both models, but the saving differs, and with two models we
> can't separate the training from the answer style. [§2]

**J4. Was the sentence inserted in every Qwen3-4B trace?**

> Only where the budget cut the thinking: 180 of 240 traces. The rest ended on their own. [FINAL_GRID_WRITEUP.md]

**J5. Would this hold on other models or datasets?**

> We don't know. We tested two models on one dataset. Our guess is that the saving depends on how much the model
> relocates, which has to be measured per model.
> ⚠ Don't say "it generalizes". Only R1-7B and Qwen3-4B are in the report.

**J6. What about larger models, or frontier APIs?**

> Not tested: our hardware was one consumer GPU. Larger models may stop more cleanly, which would leave less to save.

## K. Limitations and threats to validity

**K1. What are the main limitations?**

> One dataset, 120 questions, one sample, so we can't resolve differences under about 5 points at one budget. The full
> set of interventions on one model only. 4-bit quantization. A grader without symbolic equivalence. Two exit wordings.
> [§6]

**K2. Does quantization change the conclusions?**

> Absolute accuracies are below published full-precision numbers. Every comparison is within one model and one
> quantization on the same questions, so we rely on the differences. [§6]

**K3. Could data contamination explain anything?**

> The models may have seen MATH-style problems in training. That affects every condition alike, and our claims are
> about differences between conditions. [Ethics]

**K4. The unbudgeted reference stops at 12,000 tokens. Is that a problem?**

> It affects 7–8% of traces, and only the unbudgeted reference. [§6]

**K5. Is the grader biased toward short answers?**

> It reads only the last `\boxed{}`. Its main weakness is missing equivalent forms, the same way in every condition.
> [§3.4]

**K6. Is "cutting mid-sentence" unrealistic?**

> It's what a hard token budget does in practice. The paragraph cut tested a gentler version, and it didn't help.

## L. Takeaways and future work

**L1. What should a practitioner do?**

> Report total tokens, not just the thinking budget. If you use a budget, add an exit sentence at the cut: it's safe for
> accuracy on both our models, but measure how much it saves on yours. [§5, §7]

**L2. What would you do with more time?**

> More models, especially ones whose answers are already short; a dataset with longer answers; several samples per
> question, to resolve differences of a few points; and a small search over exit wordings.

**L3. What surprised you most?**

> That the extra answer text, which looks like useful reasoning, doesn't change accuracy: removing it costs nothing
> measurable, and letting it finish gains nothing measurable.

**L4. If you started again, what would you do differently?**

> Measure the oracle ceiling and the noise floor first, before designing the allocator.

## Things not to say

- Force is "worse" than cap. (None of those differences is significant.)
- The exit sentence has "no cost". (Losses under about 5 points aren't ruled out.)
- "Wait" makes the model overturn correct answers. (Not analyzed.)
- The results generalize to other datasets or models. (Two models, one dataset.)
- Any number for R1-1.5B or GPT-OSS-20B. (Not in the report; if slide 13 still shows them, find out where they came
  from first.)
