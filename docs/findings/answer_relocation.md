# The Answer-Channel Relocation, Quantified

*This mechanism was measured repeatedly and independently. It is the most transferable finding in
the project, and it is also what corrupted an earlier AIME measurement.*

---

## The mechanism

A thinking budget does not remove work. It moves the work.

When `--reasoning-budget` forces `</think>`, the model stops using the hidden reasoning channel and
continues the same calculation as visible answer text. Nothing is saved; the tokens change channel.
Measured on the same model and task, as answer share of generated tokens:

| arm | total tokens/q | reasoning/q | answer/q | answer share |
| --- | --- | --- | --- | --- |
| unbudgeted | 3,559 | 3,235 | 307 | **9%** |
| B=4096 | 2,372 | 1,926 | 440 | 19% |
| B=2048 | 1,903 | 1,397 | 502 | 26% |
| B=1024 | 1,510 | 888 | 616 | **41%** |

Reasoning falls monotonically with the budget **while the answer share rises from 9% to 41%**. The
saving in the reasoning channel is partly repaid in the answer channel.

## The extreme case, on AIME

AIME 2024 at a 1,024-token thinking budget shows the same thing at an order of magnitude more.
Measured with a 40,000-character cap so the cap is not what stops the answer:

| id | thinking tokens | answer tokens | outcome |
| --- | --- | --- | --- |
| 2024-II-4 | 1,014 | 1,971 | correct |
| 2024-I-4 | 1,022 | 1,903 | correct |
| 2024-I-3 | 1,024 | 3,018 | correct |
| 2024-II-12 | 1,024 (at cap) | **13,589** | wrong |
| 2024-I-8 | 1,021 (at cap) | **14,635** (cap hit) | wrong |

**Every one of these runs used its entire 1,024-token thinking budget** — the cap was binding in
all five cases. What differs is the answer length, by a factor of seven: problems the model can do
finish in about 2,000 answer tokens, while problems it cannot do generate 13,000–14,000 tokens of
visible calculation before running out of room.

So a tight thinking budget produces a bimodal cost profile rather than a uniform saving. The
budget removed the hidden channel, and the hard problems immediately refilled the visible one.
The average token count for such an arm is therefore not a measure of efficiency — it is a
mixture of a genuinely cheap population and a population that is expensive *and* wrong.

A budget of 1,024 did not produce a cheap run; it produced runs whose reasoning moved somewhere it
could be measured, and then truncated.

This is why a tight thinking budget is not a straightforward cost saving, and why the answer-cap
rate has to be reported next to every accuracy figure.

## How it corrupted a measurement

An AIME fixed grid used `--answer-cap 3000` and fired on 29/30, 25/30 and 21/30 generations at
B=1024/2048/4096, against 0/30 unbudgeted. It reported 6.7% / 33.3% / 36.7% against 46.7%
unbudgeted — apparently a 40-point collapse from capping the budget.

It was not. The budgeted arms had their answers cut off before reaching a final answer
(`"...Simplify: \[ -75/24 ="`), while the unbudgeted arm was never truncated. The comparison was
**truncated versus untruncated**, not budgeted versus unbudgeted. Both runs are marked
`REJECTED.md`.

The relocation is real; that particular attempt to measure its effect on accuracy was not.

## Answer length predicts failure — but only when the thinking channel is capped

Across the corrected AIME grid, wrong answers are consistently longer than right ones **under a
thinking budget**:

| arm | correct: mean answer | wrong: mean answer | ratio |
| --- | --- | --- | --- |
| B=1024 | 4,982 (n=12) | 10,872 (n=18) | **2.2×** |
| B=2048 | 3,702 (n=15) | 9,670 (n=15) | **2.6×** |
| B=4096 | 1,491 (n=12) | 8,373 (n=18) | **5.6×** |
| **unbudgeted** | 507 (n=15) | **194** (n=15) | **0.4× — reversed** |

**The signal inverts when the budget is lifted.** Under a cap, a model that cannot solve the
problem keeps calculating in the visible channel, so long answers mean failure. Unbudgeted, the
work happens in the thinking channel instead and the visible answer is short either way — the few
very long ones there are simply cases where the model ran out of context before finishing.

So an answer-length threshold is a viable **early-stopping criterion only inside a fixed-thinking
regime**. It is not a general difficulty or correctness signal, and applying it to unbudgeted
generation would flag the wrong examples. Whether stopping the long capped generations would help
or merely save tokens remains untested — by this evidence the long ones are already lost.

## The guard

**An arm's answer-cap rate must be comparable to the arm it is compared against.** A rate of 83%
should stop the analysis before the accuracy is read. This is now explicit in the pipeline:
`analyze.py` reports `answer_cap_rate` per arm, and `full_table.py` prints it for every row.

The related trap is the one this project hit first: thinking-token counts under a cap do not
describe cost. A trace that stops at the budget has its length set by the budget, not by the task
— which is why the per-query *total* is the number to read, and why `budget` is never a cost.

## What it implies for the research question

The relocation shortens the distance between "cap the thinking" and "cap the whole generation".
If the work simply changes channel, then a policy that budgets only the thinking channel is not
controlling the total — it is controlling where the tokens are counted. Measured: capping thinking
at 1,024 on AIME cut the total from 11,164 to 9,557 tokens per query, a **14% saving**, where
comparing reasoning channels alone would suggest 91%.

Any budget-allocation method therefore has to budget the **whole** generation, or it will appear to
save tokens while the total barely moves.

This is exactly the failure the retracted AIME measurement fell into, which is why it is worth
stating as a design constraint rather than an observation: **a budget on one channel is not a
budget on the generation.**
