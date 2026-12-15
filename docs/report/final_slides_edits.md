# Final presentation: edits to "Final Presentation CSE5539.odp"

*Written 2026-12-06 from a read of the 15-slide .odp. Every number below is from `FINAL_GRID_WRITEUP.md` or
`Final_Report_tex/main.tex`; nothing new was run. For Fan (TODO item 12).*

The course grades the presentation on **methodology, related prior work, results, and staying within 10–15 minutes**
(`docs/course/requirements.txt`, §4.1). The results slides are in good shape after the fixes below. Two slides are
missing: related work and the final setup.

## 1. Must fix: slide 13 (Model Differences)

Three of the four rows don't match the report or have no runs in the repo:

- R1-7B answer tokens "616 → 298": the report has 616 → 199.
- The Qwen3-4B row (495 → 445, −3%, 90.0% → 89.2%) is not in the report. At B=1024 the report has an answer of 715 → 581,
  total −8%, accuracy 84.2% → 85.8%.
- R1-Distill-Qwen-1.5B and GPT-OSS-20B have no exit-sentence runs in the repo. If they came from somewhere else, find
  the source; otherwise delete both rows, along with the GPT-OSS sentence under the table.

Replacement table (B=1024, same 120 questions):

| Model | Reasoning moves into answer? | Answer tokens (cap → exit) | Total tokens (cap → exit) | Accuracy (cap → exit) |
| --- | --- | --- | --- | --- |
| R1-Distill-Qwen-7B | Yes (0.13 per removed token) | 616 → 199 | 1,572 → 1,158 (−26%) | 84.2% → 82.5% |
| Qwen3-4B | Less (0.06 per removed token) | 715 → 581 | 1,736 → 1,593 (−8%) | 84.2% → 85.8% |

Text under the table:

> R1-7B moves more of its cut reasoning into the answer, so the exit sentence saves 26% of total tokens. Qwen3-4B saves
> only 8%: most of its answer is a full worked solution it writes even without a budget. Neither accuracy change is
> significant.

## 2. Smaller fixes

| Slide | Now | Change to |
| --- | --- | --- |
| 3–5 | Three slides on the original proposal | Merge into one slide (30 s); slide 5 lists models and datasets the final work does not use |
| 6 | "how much of the removed work are moved" | "how much of the removed work is moved" |
| 7 | Chinese draft line on the slide | "Checking the premise: a smaller thinking budget did not mean fewer tokens." (When presenting, call the table the mid-point baseline: it predates the 11/24 regrade) |
| 8 | Axis label "Thinking Budge" | "Thinking budget (tokens)" (both charts) |
| 8 | (end of second bullet) | add "No difference is significant (smallest p = 0.18)." |
| 9 | When capped, answer token from 351 -> 616 when B is 1024 | At B=1024, capping grows R1-7B's answer from 351 to 616 tokens |
| 9 | 1 removed thinking token = 0.13 extra answer tokens | Each removed thinking token adds about 0.13 answer tokens (R1-7B; 0.06 on Qwen3-4B) |
| 9 | 69% thinking budget saving -> only 54% of total saving | A 69% saving in thinking tokens is only a 54% saving in total tokens |
| 10 | Why We Give Up the Allocator? | Why We Gave Up the Allocator |
| 10 | Oracle only gains only 2.5-6.7 accuracy points… | An oracle gains only 2.5–6.7 accuracy points over the best fixed budget. |
| 10 | Ask model in prompt to give a thinking budget failed | Asking the model to choose its own budget did not work. |
| 11 | Almost every answers finish, and accuracy only changes by +0.8pts | With an 8192-token answer limit almost every answer finishes, and accuracy changes by only +0.8 points (95% CI [−2.9, +4.6]) |
| 11 | Cutting answers shot cause accuracy drops by 11-12pts – because the answer identifiers were cut off | Limiting the answer to 512 tokens lowers accuracy by 11–12 points **relative to the cap alone**, because answers are cut off before they state a result |
| 12 | Exit Sentence Shorten the Answer Without Accuracy Loss | An Exit Sentence Shortens the Answer Without Measurable Accuracy Loss |
| 12 | Cut total tokens by 26% over standard capping without significant accuracy loss. | Cuts total tokens by 26% relative to capping alone (R1-7B, B=1024). Accuracy change: −0.4 points, 95% CI [−5.0, +4.2]. |
| 12 | Same figure as slide 11 | Crop to the top half (B=1024) and box the "exit, plain" row |
| 14 | Exit Sentence is a Clean Fix: … up to 26% … | Exit sentence is a cheap fix: one plain sentence cuts total tokens by 26% on R1-7B and 8% on Qwen3-4B, with no significant accuracy change. |
| 14 | Limitation: "The exit sentence's function is limited to a subset of models. Model whose channels are separated…" | The saving depends on the model: large when the model moves its reasoning into the answer (R1-7B), small when its answer is already a full solution (Qwen3-4B). |
| 14 | (new limitation) | 120 questions per setting: the design rules out accuracy losses above about 5 points, not smaller ones. |

## 3. New slide A: Related Work (after the merged proposal slide, before "MidPoint Results")

**Title:** Related Work: Controlling How Long a Model Thinks

| Work | What it does | How ours differs |
| --- | --- | --- |
| s1 (Muennighoff et al., 2025) | Budget forcing: append "Wait" to extend thinking, insert `</think>` to stop it | We test whether forcing beats simply capping |
| L1 (Aggarwal & Welleck, 2025) | Trains the model (RL) to hit a length given in the prompt; the budget covers the whole output | No training; our budget covers only the thinking |
| Elastic Reasoning (Xu et al., 2026) | Separate budgets for thinking and solution; trains the model to answer from cut thinking | Same split, no training |
| Qwen3 report (Yang et al., 2025, §4.3) | Stops thinking at a budget with a stop-thinking instruction | We test that instruction on a model never trained with it (R1-7B) |

Bottom line: *No training. We change only what the model sees at the moment its thinking is cut, and we count both the
thinking and the answer tokens.*

Speaker notes (about 1 min): "Prior work either trains the model to respect a length, like L1 and Elastic Reasoning, or
uses decoding tricks like s1's 'Wait'. We train nothing. We ask what a plain thinking budget actually saves once you
count the answer too. The exit sentence we test later comes from the Qwen3 report; we try it on a model that was never
trained with it."

## 4. New slide B: Setup (replaces the old slide 5; goes after slide 7, before Q1)

**Title:** Setup

Left, a timeline drawn with boxes:

```
[ thinking ........ up to B tokens ] ✂ [ exit sentence? ] </think> [ answer ≤ 2048 tokens ]
```

- **Cap:** stop thinking at B tokens, or earlier if the model ends on its own.
- **Force:** if the model tries to stop before B, delete `</think>`, append "Wait", and keep going.
- **Exit sentence** (only on cut traces): "Time is up. I will not re-check or re-derive anything. I will write the final
  answer now."

Right, as bullets:

- **Models:** DeepSeek-R1-Distill-Qwen-7B, Qwen3-4B (4-bit, llama.cpp, one consumer GPU)
- **Data:** 120 MATH500 questions, 24 per difficulty level, the same 120 in every condition
- **Budgets:** 512 / 1024 / 2048 / 4096 / 8192 thinking tokens, plus an unbudgeted reference
- **Interventions** (R1-7B, B = 1024 and 2048): exit sentence; cutting at a paragraph break; answer limit of 512 or 8192
- **Metrics:** accuracy, plus thinking and answer tokens counted separately
- **Statistics:** exact McNemar test on the same questions; bootstrap 95% CIs
- **Scale:** 4,200 traces, no errors

Speaker notes (about 1.5 min): "We enforce the budget ourselves in the client, not inside the server, because the
server can't force longer thinking and doesn't limit the answer. The answer gets its own 2048-token limit, so a small
budget can't be escaped by reasoning without bound in the answer. Then we change one thing at a time at the cut: add an
exit sentence, cut at a paragraph break, or change the answer limit."

## 5. Order and timing (about 14 minutes)

| # | Slide | Time |
| --- | --- | --- |
| 1 | Title | 15 s |
| 2 | Motivation | 1 min |
| 3 | Original proposal (merged) | 30 s |
| 4 | **Related Work (new)** | 1 min |
| 5–6 | MidPoint results, premise check | 1 min |
| 7 | **Setup (new)** | 1.5 min |
| 8 | Q1: force vs cap | 1.5 min |
| 9 | Q2: relocation | 1.5 min |
| 10 | Why we gave up the allocator | 1 min |
| 11 | Q3: relocated text does not raise accuracy | 1.5 min |
| 12 | Exit sentence | 1 min |
| 13 | Model differences | 1 min |
| 14 | Takeaway | 1 min |
| 15 | Q&A | — |

## 6. Likely questions

1. *Only 120 questions per setting; nothing is significant?* The direction is the same across budgets; only p < 0.05
   results are treated as findings; the appendix gives the noise floor (3.4–6.2% of questions flip between two samples).
2. *Does the exit sentence really not hurt accuracy?* Pooled over both budgets: R1-7B −0.4 points [−5.0, +4.2],
   Qwen3-4B +2.9 [−0.4, +6.7]. Large losses are ruled out, small ones are not.
3. *Where does the sentence come from?* The Qwen3 technical report, §4.3. We test whether it works on a model never
   trained with it.
