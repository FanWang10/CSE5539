# REJECTED — do not cite this run

This run is archived and excluded from every analysis. It is kept only as a record of how it
misled, because the number it produced is plausible enough that it would otherwise be cited.

## What it reports

83.3% accuracy at 4,430 tokens/query for the `--ablate alloc-only` arm — which reads as a good
result: it matches SC@N's accuracy for 43% fewer tokens.

## Why it is invalid

`reused_probe` is **false for all 30 questions**. The runner was invoked with
`--probe-budget 4096`, and because every allocated budget was 512–3072, the probe's budget never
matched an allocation, so the probe was **never reused**. Each question therefore generated a
second trace at its nominal budget — and those traces ran to a mean of **2,130 reasoning tokens
against a nominal `B=1024`**, so the budget label did not describe the cost at all.

The arm measured a fixed ~4,096-token generate, i.e. a **fixed-budget run wearing an allocation
label**. It says nothing about per-question allocation.

## What replaced it

`--probe-budget 1024`, which makes most allocations at or below the probe so the rollout is
genuinely reused. That run reports **76.7% at 1,636 tok/query** against fixed B=1024's 80.0% at
1,510 — worse on both axes, which is the honest result.

Note that the replacement is *also* impaired, for a different reason: 28 of 30 probes hit the
1,024 ceiling exactly, so the allocation degenerates to a single budget. Both failures together
are the finding: **no probe budget is simultaneously high enough to differentiate questions and
low enough to be reusable.**

## Guard added

`run_experiment.py` now records `reused_probe` per question and reports `probe_reuse`
`{count, of, rate}` in `summary.json`, with a note stating that zero reuse means the probe budget
exceeded every allocation. `scripts/clean_results.py` archives any run directory containing this
file, so it cannot reappear in the analysis tables.
