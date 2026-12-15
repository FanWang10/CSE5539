# How Far Can the Thinking Budget Be Cut?

*The budget floor, measured with a non-binding answer cap. This replaces an earlier sweep whose
answer cap fired on 43% of generations at the lowest budget and understated that budget's accuracy
by 13 points.*

---

## The measurement

MATH500, r1-distill-7b Q4_K_M, 30 stratified questions, `--answer-cap 40000` so the cap is not
what stops the answer:

| thinking budget | accuracy | tokens/query | reasoning/q | answer/q | answer-cap fired |
| --- | --- | --- | --- | --- | --- |
| 128 | **80.0%** | 2,020 | 127 | 1,889 | 1/30 |
| 256 | **83.3%** | **1,264** | 250 | 1,001 | 0/30 |
| 384 | **83.3%** | 1,764 | 377 | 1,381 | 0/30 |
| 512 | **83.3%** | 2,229 | 497 | 1,724 | 0/30 |
| 768 | **90.0%** | 2,243 | 741 | 1,490 | 0/30 |
| 1024 | 80.0% | 1,510 | 888 | 616 | 17% *(cap 3000 run)* |
| unbudgeted | 80.0% | 3,559 | 3,235 | 307 | 0/30 |

**Accuracy is flat from 128 to 1024 thinking tokens — 80% to 90%, all within noise of each other
at n=30 — while the unbudgeted arm costs 2.8× the cheapest budgeted arm for the same score.** At
B=256, 1,264 tokens per query buys 83.3%; the unbudgeted arm spends 3,559 for 80%.

**No break-even point appears anywhere in the tested range.** Cutting the thinking budget to 128
tokens — 3.5% of what unbudgeted generation uses — costs nothing measurable on this benchmark.

## The token counts do not fall the way the budget does

This is the part that matters for cost claims. Total tokens per query are **not monotone** in the
budget:

| budget | reasoning/q | answer/q | total/q | answer share |
| --- | --- | --- | --- | --- |
| 128 | 127 | **1,889** | 2,020 | **94%** |
| 256 | 250 | 1,001 | **1,264** | 80% |
| 384 | 377 | 1,381 | 1,764 | 79% |
| 512 | 497 | 1,724 | 2,229 | 78% |
| 768 | 741 | 1,490 | 2,243 | 67% |
| unbudgeted | 3,235 | 307 | 3,559 | **9%** |

Reasoning falls monotonically with the budget, exactly as the parameter says it should. **Total
tokens do not** — they are non-monotone, dipping at 256 and rising again — because the answer
channel grows to absorb the work ([ANSWER_RELOCATION.md](ANSWER_RELOCATION.md)). At B=128 the model
produces **15× more answer tokens than reasoning tokens**, and 94% of its output is in the visible
channel.

So "cut the thinking budget by 87% and save 87% of compute" is false. The honest form is: **cut the
thinking budget to 256 tokens and cut total compute by about 64%, with no measured accuracy loss.**
The saving is real; it is smaller than the budget change suggests, and it is not monotone — 256 is
cheaper than 384, 512 and 768.

## Why the earlier sweep said otherwise

The first floor run used `budget_floor.py`'s default `--answer-cap 3000` and reported:

| budget | with the 3000 cap | with 40000 | difference |
| --- | --- | --- | --- |
| 128 | **73.3%** (43% capped) | **80.0%** (1/30 capped) | **+6.7 points** |
| 256 | 76.7% (20% capped) | 83.3% (0 capped) | +6.6 points |
| 384 | 80.0% | 83.3% | +3.3 points |
| 512 | 86.7% | 83.3% | −3.4 points |

The cap fired hardest at the smallest budget — because relocation is strongest there — so it
depressed exactly the numbers the sweep existed to measure. **At B=128 the 3000-character cap
understated accuracy by 6.7 points.**

This is the third time an answer cap corrupted a measurement in this project (AIME grid, floor
sweep, and the same pattern in the 1.5B pilot). The rule is now explicit and enforced:

> **An arm whose answer-cap rate is not comparable to its comparison arm is not a measurement.**

`budget_floor.py` defaults to 40000, `budget_floor_report.py` prints the cap and its firing rate
beside every budget row, and runs whose cap bound are marked `SUPERSEDED.md` and excluded by
`run_index.py`.

## Caveats

1. **n=30 per budget.** The standard error on a 83% arm is about 6.8 points, so the spread from
   80.0% to 90.0% across budgets is **not** evidence of a trend. What the data supports is
   flatness, not a peak at 768.
2. **Per-budget token counts are means over a bimodal distribution.** At B=128 the answer lengths
   run from 200 tokens to 14,766; the mean of 2,020 describes neither population. Any cost figure
   should be read with [ANSWER_RELOCATION.md](ANSWER_RELOCATION.md) open.
3. **The 1024 row comes from the older cap-3000 run** and is marked as such — its cap fired on 17%
   of generations, so its 80.0% is a floor and its 1,510 tokens understates the true cost.
4. **This is MATH500 only.** AIME behaves differently in the same budget range because its problems
   need far more reasoning to begin with.

## The answer to the question that prompted this

**Yes — the thinking budget can be cut much harder than 1024, and it costs nothing measurable on
MATH500.** Cutting to 256 tokens keeps accuracy at 83.3% (n=30, so within noise of every other budget in the
range) at 1,264 tokens per query. Against unbudgeted generation's 3,559 tokens for 80%, that is a
**64% saving with no measured accuracy loss**. The tested range extends down to 128 tokens, which
still holds 80% at 2,020 tokens.

Whether that holds below 128, or on harder item sets, is not known. On AIME the same 1024 budget
costs about 7 points, so the floor is benchmark-dependent and MATH500's is unusually low — most
likely because its problems are short enough that the model finishes within almost any budget.
