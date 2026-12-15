# AIME at n=120: The Budget Costs Nothing, and the Answer Channel Takes Over

*Added 2026-10-03. Replaces the earlier AIME budget discussion, which rested on n=30 and on an
answer-cap artifact.*

---

## The result

Same model, same 120 questions, three thinking budgets:

| arm | accuracy | reasoning/q | **answer/q** | total/q | answer share | cap fired | context-cut |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B=1024 | 39.2% [30.9, 48.1] | 1,021 | **8,488** | 9,528 | **89%** | 22/120 | 14/120 |
| B=2048 | 42.5% [34.0, 51.4] | 2,026 | **7,060** | 9,117 | **77%** | 15/120 | 25/120 |
| unbudgeted | **44.2%** [35.6, 53.1] | 10,567 | **394** | 11,008 | **4%** | 0/120 | 39/120 |

**Cutting the thinking budget from unbudgeted to 1,024 costs 5 points and 13% of total tokens — and
all three intervals overlap heavily.** At n=120, where each point is 1.2 questions, a 5-point
difference is about six questions, so this is *indicative rather than established*, but the measured
cost is far smaller than the earlier n=30 reading suggested (which claimed ~7 points, and before the
answer-cap correction, a 40-point collapse).

## The answer channel absorbs almost everything

This is the cleanest demonstration of the relay in the whole project, because AIME's traces are long
enough that the two channels are both large and separately visible:

| | reasoning share | answer share |
| --- | --- | --- |
| B=1024 | 11% | **89%** |
| B=2048 | 22% | **77%** |
| unbudgeted | 96% | 4% |

**Total generation barely moves** — 11,008 → 9,528 tokens, a 13% fall — while the thinking channel
falls by **90%**. Anyone reporting "we cut reasoning tokens by 90%" would be accurate about the
channel and wrong about the cost by a factor of seven.

Note also the non-monotonicity: total is *lowest* at B=2048, not at the tightest budget, because
B=1024's answer channel is so inflated it overshoots. A cheap-budget policy that reads the total
column would pick 2048, not 1024.

## The two source splits are not equally hard, and must be reported separately

| split | B=1024 | B=2048 | unbudgeted |
| --- | --- | --- | --- |
| `aime2024` (30) | 46.7% | 46.7% | **50.0%** |
| `aime_validation`, AIME 2022–23 (90) | 36.7% | 41.1% | 42.2% |

**AIME 2024 is systematically easier for this model by roughly 5–10 points.** The published 55.5%
was measured on AIME 2024 alone, so the clean comparison is against that subset — our 50.0% is a
5.5-point shortfall on 30 questions, well inside noise — and **not** against the pooled 44.2%.
Pooling two difficulties and comparing the mixture to one of them would understate our agreement
with the literature, which is why `scripts/aime_n120.py` prints the split beside every figure.

## What this does to the earlier claims

1. **"A 1,024-token budget collapses AIME by 40 points"** — withdrawn earlier as an answer-cap
   artifact. Now measurable properly: **the cost is about 5 points, and not established.**
2. **"The 16k window caps AIME"** — already refuted by the 32k run (43.3% at 32k versus 50.0% at
   16k, with 21% more tokens). The 32k arm remains excluded from the headline because it is a
   different context and therefore not comparable to these three.
3. **The answer-channel relocation is not a MATH500 peculiarity.** It is stronger here (89% versus
   86% at comparable budgets) and it is the dominant effect. This is the project's most transferable
   finding.

## Cross-family: the same shape, and a family-specific answer channel

AIME combined at n=120 per budget, both models:

| model | budget | accuracy | 95% CI | reasoning/q | **answer/q** | total/q | cap fired |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | 1024 | 39.2% | [30.9, 48.1] | 1,021 | **8,488** | 9,528 | 22/120 |
| R1-Distill-7B | 2048 | 42.5% | [34.0, 51.4] | 2,026 | **7,060** | 9,117 | 15/120 |
| R1-Distill-7B | unbudgeted | 44.2% | [35.6, 53.1] | 10,567 | 394 | 11,008 | 0/120 |
| **Qwen3-4B** | 1024 | 45.8% | [37.2, 54.7] | 1,020 | **9,633** | 10,699 | 26/120 |
| **Qwen3-4B** | 2048 | **49.2%** | [40.4, 58.0] | 2,039 | **9,240** | 11,324 | 16/120 |

**The relay replicates in a second family, and more strongly.** Qwen3-4B's answer channel is
**9,240–9,633 tokens** against the 7B's 7,060–8,488, at essentially the same reasoning budgets. Its
reasoning channel stops at the budget while its total sits near 11k, so the budget is controlling
almost none of its output.

**A 4B model outscores the 7B on AIME** — 49.2% against 42.5% at B=2048 — the same inversion as on
MATH500. On these two benchmarks the 7B R1-Distill is not the stronger model, and any claim that a
larger distill is better here is unsupported by our data.

**Qwen3-4B's AIME cost of budgeting is not determinable**: it has no unbudgeted arm, so
`scripts/decide.py` returns CANNOT DECIDE rather than guessing. That is the honest output and the one
gap left in this table.

## The decision procedure now separates the two benchmarks

Running `scripts/decide.py` on each pair returns **different verdicts**, which is its first
out-of-sample test:

| pair | F_L at the low budgets | oracle headroom | verdict |
| --- | --- | --- | --- |
| MATH500 | 0.94–0.98 | ~~+0.0~~ **+2.5 to +6.7** (corrected) | HEADROOM IS SMALL BUT NON-ZERO — see `HEADROOM_CORRECTION.md` |
| AIME combined | 0.97–1.00 | **+8.3** | ALLOCATION MAY PAY |

Both have saturated tails, so **the tail is not what distinguishes them — the headroom is.** That is
a refinement of the procedure rather than a confirmation of it: F_L saturation says a budget is
cheap to impose, and only the headroom says whether allocating it can buy anything. MATH500 has
cheap budgets and nothing to buy; AIME has cheap budgets and something to buy.

The AIME headroom is +8.3 points at n=120, down from +13.3 at n=30 — the larger sample halved it,
which is the same direction every other n=30 reading in this project moved.
