# The Budget Cliff — RETRACTED, AND THE CORRECTED MEASUREMENT IS THE OPPOSITE

> **Status: WITHDRAWN.** The numbers this document was built on came from a run whose
> `--answer-cap` truncated 83% of generations, so they measured answer truncation rather than the
> thinking budget. The corrected measurement, with a cap that does not bind, **reverses the
> conclusion**: capping the thinking budget at 1,024 on AIME costs only about 7 points, not 40.
>
> Kept rather than deleted, because the failure mode is instructive: an artifact produced a
> dramatic, publishable, and entirely wrong 40-point effect in the direction the hypothesis
> predicted.

---

## The corrected measurement

AIME 2024, 7B, 16k context, `--answer-cap 40000` so the cap is not what stops the answer:

| arm | accuracy | mean reasoning | mean answer | **total/query** |
| --- | --- | --- | --- | --- |
| unbudgeted | 46.7% | 10,776 | 356 | 11,164 |
| **B=1024** | **39.3%** (n=28) | **1,021** | **8,320** | **9,357** |

**Capping the thinking budget at 1,024 costs 7.4 points, not 40.** The original claim of a
40-point collapse came entirely from the answer cap: with `--answer-cap 3000`, answers were cut off
before reaching a final answer and every such question scored wrong.

## What the correction reveals instead

The interesting result is not a cliff. It is that **the budget saves less than it appears to, and
the saving is bought by moving work into the answer channel**:

| | reasoning | answer | answer share of output |
| --- | --- | --- | --- |
| unbudgeted | 10,776 | 356 | **3%** |
| B=1024 | 1,021 | 8,320 | **89%** |

The total falls only from 11,164 to 9,357 tokens — a **16% saving**, not the 91% that comparing
reasoning channels alone would suggest (10,776 → 1,021). The thinking budget removed the hidden
channel and the hard problems immediately refilled the visible one.

The answer-length distribution at B=1024 is heavily right-skewed: minimum 516, p25 3,018, **median
9,145**, p75 13,589, maximum 15,252. So a tight thinking budget does not produce a uniformly cheap
arm; it produces a **bimodal** one where easy problems are cheap and hard problems become
expensive *and* are more likely to be truncated (6 of 28 hit the answer cap, 5 of 28 hit the
context ceiling).

## What was withdrawn

- The claim that capping at 1,024 collapses AIME by 40 points. **It costs 7.4.**
- The claim that the budget is "decisive" on AIME.
- The conditional restatement of the project's headline that rested on it. The MATH500 finding
  (accuracy flat across budgets) stands on its own; AIME now shows a small cost, not a cliff.

## What survives unchanged

- **AIME needs far more reasoning than MATH500**: 11,164 tokens per query against 2,251, five times
  more, measured on the unbudgeted arm alone.
- **The 16k window truncates a large share of AIME generations** — 11 of 30 unbudgeted, and 5 of 28
  at B=1024.
- **The answer-channel relocation is real and measured** in both regimes. It is the reason the
  original measurement failed, and it is the more transferable finding:
  [ANSWER_RELOCATION.md](ANSWER_RELOCATION.md).

## The guard this produced

`answer_cap` is reported per arm. **When the answer-cap rate differs sharply between arms, those
arms cannot be compared.** An 83% overall rate should have stopped the analysis before the numbers
were read — the report printed it and it was not checked. Three further guards came out of the same
episode:

1. `run_index.py` excludes any run carrying `REJECTED.md` **or** `SUPERSEDED.md`, so a withdrawn
   measurement cannot leak into a table.
2. `LlamaServer.start()` refuses to launch when its port is already bound. An orphaned server made
   a new one fail to bind while `wait_ready()` still saw the orphan answer `/health`, so the client
   silently used the wrong reasoning budget and two servers stalled the machine at 3.0 GB free RAM.
3. Runs are marked superseded rather than continued when a configuration turns out to be wrong, so
   the partial data is preserved as a record without being analysed.

## Still running

B=2048 and B=4096 on AIME have not completed. The trend from the two budgets measured so far is a
small cost rather than a cliff, but the shape across the grid is not yet known.
