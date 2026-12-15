# Positioning: Budget Prediction and Length-Controlling Classifiers

*Added 2026-10-05, in response to two proposed directions. Both are published; this records the
precedents precisely, what our own data says about whether they can work here, and the one narrow
angle that is still open.*

---

## The two proposals

1. **Train a classifier to control thinking-chain length.**
2. **Prompt the model to first estimate a sensible thinking budget, then apply it** — i.e. let the
   model self-select its budget, to cut cost or raise accuracy.

---

## Both are published. This is not a gap in the literature.

### Option 2, exactly as proposed: SelfBudgeter

**Li, Dong, Ma, Zhang, Sui (PKU) — "SelfBudgeter: Adaptive Token Allocation for Efficient LLM
Reasoning", [arXiv:2505.11274](https://arxiv.org/abs/2505.11274), Findings of ACL 2026.**
*Verified: full paper read.*

Their method is directly the proposal, and they state the motivation in the same terms:

> "the model learns to pre-estimate the reasoning cost based on the difficulty of the query" …
> (1) "estimate the minimal token budget required for correct responses when users do not specify
> token constraints, and (2) generate responses of corresponding lengths"

**Their prompt template is nearly the proposed wording:**

> "You should first estimate the total number of tokens you will need to answer this question based
> on its difficulty… The token budget and whole solution are enclosed within `<budget></budget>` and
> `<solution></solution>` tags"

Model: **DeepSeek-R1-Distill-Qwen-1.5B** — our small model, same family.
Result: **74.47% response-length reduction on MATH with a 2.16-point accuracy change**;
on GSM8K, +3.18 points *with* length reduction. Budget adherence 95.8–97.7% within 50%.

**The load-bearing detail: it needs training.** Their pipeline is a **cold-start SFT then GRPO**
("budget-guided GPRO"), full-parameter, with three reward terms (correctness, minimal budget,
length-budget consistency). Their own text explains why the prompt alone is insufficient:

> "we observe that requiring the model to simultaneously master multiple objectives — learning the
> new output format, providing appropriate token budgets, generating solutions of corresponding
> lengths according to the budget, while maintaining or improving accuracy — proved excessively
> challenging. After extended training periods, the model often only succeeds in adopting the output
> format without achieving the other goals."

So the prompt-first format is **their cold-start stage, not their method**. The method is the RL.

**Also relevant: SelfBudgeter never reports the answer channel.** Their length figures are total
response length. That is exactly the accounting our λ correction addresses — and it means their
74% figure is a *total* claim, which is the honest way to make it.

### Option 2 as pure prompting, without training: a direct attempt, and it failed

**ChicagoHAI — `lm-predict-thinking-codex`, "Can LMs predict their own thinking tokens?"**
*Verified: repository README read at raw.githubusercontent.com.*

> "Prediction-aware prompting produced weak calibration: **MAE ≈ 198 tokens, correlation ≈ 0.14**
> between predicted and actual reasoning tokens. **83% of cases exceeded the stated budget**; some
> predictions were extreme (e.g. 1880 tokens). Task accuracy was 0 on a 20-example GSM8K subset, so
> efficiency gains were not observable with this small model."

**This is the closest thing to the proposal as a prompt-only method, and it reports a negative
result.** Caveats that keep it from being decisive: the model is **Qwen2.5-0.5B-Instruct**, the set
is **20 GSM8K items**, and accuracy was **0** — so it is underpowered to the point of being
uninformative about the accuracy side. It is evidence that naive prompting calibrates badly on a
tiny model, not that the approach fails on a capable one.

### Option 1, the classifier: several published variants

| work | what it is | why it differs |
| --- | --- | --- |
| **AdaCtrl** — Huang, Wang, Zhong, Su, Feng, Cao, Fung, [arXiv:2505.18822](https://arxiv.org/abs/2505.18822) | difficulty-aware budgeting | trained |
| **When to Continue Thinking** — Zhang, Ruan, Ma et al. (Meituan), [arXiv:2505.15400](https://arxiv.org/abs/2505.15400) | adaptive thinking-mode switching | trained |
| **DART** — Lee et al., EMNLP 2026 Findings, [arXiv:2606.23181](https://arxiv.org/abs/2606.23181) | **training-free**: two no-think drafts + draft entropy → thinking budget; "+9.0 points on Olympiad-level math, +22.5 on code… thinking-token use drops by 32–73%" | no classifier; the signal is the model's own draft agreement |
| **Coupling Tax** learned allocator — [arXiv:2605.07686](https://arxiv.org/abs/2605.07686) App. Z.3 | MLP over 13 hand-crafted features (question length, LaTeX markers, topic keywords), predicting the min-sufficient budget; "saves 46.6% of tokens over the fixed-max policy on a held-out test split (n=100), achieving **77% of the oracle bound**; Br prediction accuracy 65.0% vs 56.6% majority" | one of our two closest competitors, and it is **GSM8K-only** |
| **Zuo & Zhu** — [arXiv:2506.12721](https://arxiv.org/abs/2506.12721), ICLR 2026 | bandit allocation under a shared budget; priorities learned online | multi-sample regime with a PRM/judge oracle |
| **AdaptThink** — Zhang et al., 2025 | teaches the model when to think | trained |

**So a length-controlling classifier is not a new contribution.** And the Coupling Tax already
reports the number our version would be measured against: **77% of the oracle bound, on GSM8K.**

---

## What our own data says about whether either can work here

This is the part that should decide the question, and it is measured, not cited.

### (a) The headroom is small, and it is within the sampling noise

| benchmark | oracle headroom over best fixed | single-sample noise floor |
| --- | --- | --- |
| MATH500 | **+2.5 to +6.7 points** | **3.4–3.5%** |
| AIME combined | **+8.3 points** | not measured |

**A classifier can recover at most the headroom.** On MATH500 that is +2.5 to +6.7 points, and the
between-budget disagreement producing it is the same magnitude as the single-sample noise floor — so
no single-sample study, ours included, can currently attribute it to difficulty structure. See
`docs/HEADROOM_CORRECTION.md`. **On MATH500 the honest verdict is that both proposals are trying to
predict something we cannot yet measure.**

### (b) The per-question signal is not there on MATH500

Features were permutation-tested: **p = 0.16–0.92 for every feature on every run.** The cause is
structural and we can name it — Levels 1–3 are saturated at 92–94%, so only **2–3 unsolved questions
per sample** carry the entire contrast. A classifier fitted there is fitting noise. This is the same
wall the Coupling Tax allocator avoided by working on GSM8K, where the Coupling Tax reports
**31.8% of questions are "impossible"** — that mass is what creates the headroom, and MATH500 does
not have it (7.5–10.8% unsolvable at *every* budget).

### (c) The disagreement is not monotone, so "hard → more budget" is not a learnable rule

| model | solved only at B=128 | solved only at B=512 | solved at neither |
| --- | --- | --- | --- |
| R1-Distill-7B Q4 | 8 | 9 | 9 |
| R1-Distill-7B Q6 | 4 | 7 | 13 |
| Qwen3-4B | 6 | 2 | 13 |

**Roughly balanced in both directions.** A length classifier trained on a difficulty label would
systematically spend *more* on questions that some of the time are solved *only* by the tight
budget. The target is not monotone in difficulty, which is a real obstacle, not a tuning issue.

### (d) Option 2 has an accounting trap we are unusually well placed to expose

DART reports **accuracy against always-thinking *plus* a thinking-token reduction**. That is
**precisely the accounting pattern our λ correction was built to measure**: a saving computed from
the thinking channel alone overstates the real total saving by **2.1× to 6.7×** in our measurements
(`docs/ANSWER_RELOCATION.md`, `scripts/saving_decomposition.py`).

**A tightening thinking budget moves work into the answer channel.** So a self-estimated-budget
method that reports "thinking tokens down 73%" may have cut total cost by far less. **None of the
budget-prediction papers we found report the answer channel for their own method** — SelfBudgeter
reports total length (honest, and better), DART reports thinking tokens (the trap).

---

## The narrow angle that is actually open

**Options 1 and 2 as contributions are gone. What is open is the *evaluation* of them, and we have
two things nobody else has:**

1. **A matched-cost, channel-decomposed protocol.** Report accuracy against the best fixed budget at
   the same **average total** tokens, with the answer channel included. This is `scripts/decide.py`
   plus the λ correction. The Coupling Tax also accounts totals; DART does not.
2. **A single-sample noise floor**, so a predicted-budget gain can be tested against resampling
   rather than assumed. **No budget-prediction paper we found reports this.**

**What that buys, concretely:** take the SelfBudgeter prompt template *unchanged* — the exact
wording the proposal describes — apply it **without any training**, and measure against a fixed
budget at matched average total tokens. Three outcomes, all publishable:

* **(i)** It works untrained → SelfBudgeter's RL is not necessary, which contradicts its own stated
  cold-start finding and would be a useful negative result *about their method*.
* **(ii)** It fails to calibrate, as ChicagoHAI found on a 0.5B → we reproduce their negative result
  **on a capable model** with proper power, where their version could not distinguish anything
  (accuracy 0, n=20).
* **(iii)** It calibrates but the gain is within the noise floor → the headline finding.

**All three are informative, and the cost is one measured arm on the benchmark that has headroom.**

---

## Outcome, 2026-10-06: the cheap test was run and it failed

Rung 1 and rung 2 above were run on the local 7B. **Result: the untrained prompt cannot produce a
usable budget.** Verbatim prompt 0/13; few-shot k=3 with measured exemplars 0/19; the only variant
that produced numbers copied a concrete example value (all four = 1536) and the example's answer.
Full detail in [SELFBUDGET_NEGATIVE.md](../findings/selfbudget_negative.md).

That is outcome **(ii)** — calibration failure — reached on a capable model with proper power, where
the prior prompt-only attempt could say nothing. It also **confirms the premise of SelfBudgeter's
design**: they cold-start on the format because the format does not come for free.

## Recommendation

**Do not start either as a new main contribution.** Both have direct published precedents, including
one that used our small model with our proposed prompt and reported a 74% length reduction.

**If you want these ideas in the paper, the defensible version is (b) below.**

| option | cost | expected outcome |
| --- | --- | --- |
| **(a)** Train a classifier | highest: training infra plus a fair comparison against AdaCtrl/DART/the Coupling Tax allocator, on one model family | likely a weaker version of published work. **Not recommended.** |
| **(b) Self-estimated budget on AIME, untrained, matched-cost** | low: a prompt variant plus existing budget machinery; AIME is the benchmark with measured headroom (+8.3) | a real test of whether prompting alone suffices, evaluated with a protocol the field is not using. **Recommended.** |
| **(c)** Audit DART-style claims with the λ correction | very low: mostly analysis of published numbers plus our own arms | a methodological contribution about how the whole subfield reports savings. **Recommended, and cheapest.** |

**(b) and (c) compose into one contribution**: *"budget prediction is bounded by small headroom, and
its reported savings are overstated by channel relocation unless the answer channel is counted —
here is the measurement protocol and the noise floor that make both testable."* That is a
methodology contribution this project is already equipped to make, and it does not require competing
with SelfBudgeter on their home turf.

**Placement in the paper:** a new Related Work paragraph plus an extension to the decision
procedure. The procedure currently says *whether to build an estimator*; with (b) it can also say
*what a prompt-only estimator is worth*, which is the question the proposal is actually asking.
