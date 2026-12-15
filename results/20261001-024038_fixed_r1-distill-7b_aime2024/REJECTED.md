# REJECTED — do not cite

This AIME 2024 fixed grid is invalid. The thinking-budget numbers it produced measured **answer
truncation**, not model capability.

## What it reports

B=1024 → 6.7%, B=2048 → 33.3%, B=4096 → 36.7%, against 46.7% unbudgeted. Read naively that is a
40-point collapse from capping the thinking budget, which would overturn the MATH500 result.

## Why it is invalid

The run used `--answer-cap 3000`, a **character** limit on the answer channel, and it fired on
almost every generation:

| budget | answer cap fired | accuracy |
| --- | --- | --- |
| B=1024 | **29 / 30** | 6.7% |
| B=2048 | **25 / 30** | 33.3% |
| B=4096 | **21 / 30** | 36.7% |
| unbudgeted (for contrast) | 0 / 30 | 46.7% |

The cap cuts the answer off mid-derivation, so no final answer is ever reached and the question
scores wrong. The raw content shows it directly:

```
id=2024-II-4  answer_tokens=1462
content tail: "...Simplify:
\[
-75/24 ="
```

There is no final answer in that text. Extraction returns an intermediate value or nothing, and
grading records a failure that has nothing to do with the thinking budget.

## Why the two arms were not comparable

The unbudgeted arm had `answer_cap = 0/30` and read 46.7%; every budgeted arm was heavily
truncated. So the comparison was **truncated versus untruncated**, not budgeted versus unbudgeted.

This is the answer-channel relocation documented elsewhere in this project, appearing as a
measurement artifact: forcing the model to close its thinking early does not stop it working, it
moves the work into the answer channel — and a cap on that channel then destroys the answer. The
mechanism is real; this particular measurement of it is not usable.

## What replaced it

`scripts/rerun_aime_correct_cap.ps1` re-runs the same arms with:

- `--answer-cap 16000` (≈4,000–5,300 tokens, enough for a long derivation to finish)
- `--max-tokens 32768` so the character cap is not silently replaced by the context limit
- `--ctx 32768`, because AIME needs ~11k thinking tokens and the 16k window truncated 37% of
  unbudgeted runs

That configuration measured ~10.9 GB VRAM at 32k, which is over the self-imposed 10 GB cap but
under the 12 GB the card physically has.

## Guard worth keeping

`answer_cap` is reported per arm for exactly this reason. **A run whose answer-cap rate differs
sharply between arms cannot be compared across those arms**, and 83% overall should have stopped
the analysis before the numbers were read.
