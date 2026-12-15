# Noise Field: Hardening the Strongest Remaining Contribution

*Plan written 2026-10-06. The single-sample noise floor is the only contribution that no published
paper has knocked down, so it is the one worth making robust. Two gaps are fixable locally.*

---

## What the current floor rests on, and its two weaknesses

| evidence | value | source |
| --- | --- | --- |
| 7B, n=30, seed 5539 | 5.4% | superseded — different question set |
| **7B, n=120, seed 7781** | **3.4%** | the current headline |
| 1.5B, n=20 | 13.8% | tiny |
| length split (7B, n=120) | **0.6% short half / 6.2% long half** | the most interesting sub-result |

**Weakness 1 — one model family.** A methodological claim that "most published budget tables cannot
show the structure they claim" needs to hold beyond R1-Distill. **Qwen3-4B is the second family and
is local.**

**Weakness 2 — the floor is measured in the LOOSE regime.** The 7B arm ran at a 2,048 thinking budget
and **50.4% of its traces exceeded it**, because the answer channel is not bounded by the thinking
budget. So 3.4% is a **lower bound** on the floor in the constrained regime, not the floor. The arms it
is compared against (B=128/256/512) ran *constrained*.

---

## The runs

Both self-consistency arms, matched to the fixed grid on questions, seed and cap. Run **sequentially**
— one llama-server per budget, and the client's port guard refuses a second anyway.

| # | model | budget | regime | samples | limit | seed | cap | why |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **N1** | qwen3-4b | **256** | **tight** | 4 | 120 | 7781 | 40000 | second family **and** the constrained regime in one run |
| N2 | qwen3-4b | 2048 | loose | 4 | 120 | 7781 | 40000 | same family at the loose budget, so the family and the regime can be separated |

**N1 first**, because it addresses both weaknesses at once. N2 then tells us whether any difference
between families is a family effect or a budget effect.

**What each outcome would mean**

- If Qwen3-4B's floor at B=256 is **near 3.4%**, the floor is a property of the *task and temperature*
  rather than the model, and the methodological claim generalises.
- If it is **much larger**, then the floor is model-specific and the claim must be scoped to
  "models whose per-question correctness is unstable", which is weaker but still useful.
- If it is **much smaller**, then the 7B's 3.4% was inflated by its traces exceeding the budget, and
  the constrained-regime floor is genuinely tiny — which would make the between-budget disagreement
  (6.7–14.2%) *more* likely to be real structure, strengthening the headroom finding instead.

**All three outcomes are informative**, which is why this is the right experiment to spend local GPU on.

---

## Commands

```powershell
# N1 - the tight budget, second family
python -u scripts/run_experiment.py --mode sc --model qwen3-4b --dataset math500 `
  --budget 256 --samples 4 --limit 120 --seed 7781 --temperature 0.6 `
  --answer-cap 40000 --max-tokens 16384

# N2 - the loose budget, same family
python -u scripts/run_experiment.py --mode sc --model qwen3-4b --dataset math500 `
  --budget 2048 --samples 4 --limit 120 --seed 7781 --temperature 0.6 `
  --answer-cap 40000 --max-tokens 16384

python -u scripts/noise_floor.py          # the floor, all families
python -u scripts/noise_floor_scope.py    # which regime each arm actually ran in
```

## A third gap, not addressed here

**No tight-budget multi-sample arm exists for the 7B either.** N1 gives Qwen3-4B at B=256; a matching
r1-distill-7b arm at B=256 would make the comparison like-for-like. It is ~2 h locally and should be
run third if the first two are informative — recorded here so it is not forgotten.
