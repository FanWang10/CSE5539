# Task Queue

*Single list of what is done and what remains. Started 2026-10-03 when one agent took over the
whole project; revised 2026-10-05 when the RTX 5090 came back and both machines went to work. Both
machines are in scope: the local RX 6700 XT and the remote 5090, now at **192.168.3.70**.*

Status legend: **running** / **done** / **ready** (unblocked, not started) / **blocked**.

---

## Running now

| # | Task | Machine | Progress |
| --- | --- | --- | --- |
| R1 | **The 6-arm big-model plan** | 5090 | arm 1 done (qwq-32b MATH500 greedy, 90.8%); arm 2 running (fixed, ~100/720, ETA ~10 h) |
| R2 | **Powered noise-floor measurement** — `sc`, r1-distill-7b, MATH500, B=2048, 4 samples, n=120, seed 7781 | local | 365/480 traces, ~3 h |
| R3 | `scripts/watch_remote_plan.ps1` | local | armed; 15-min interval, uses `/slots` liveness, reports UNKNOWN not idle |
| R4 | `scripts/ram_guard.ps1` | local | armed |

**Plan totals 2,160 records, not 6** — each `fixed` arm is 6 budgets × 120 questions. Measured
decode is 57–59 tok/s with a heavy tail (7.5% of greedy generations exceed 10k tokens, max 20,675),
so 12–20 h of sequential decode. `scripts/plan_eta.py` estimates from tokens, not from a per-record
timing average, because a per-question estimate from the first two records understated the rate 4×.

---

## Done — the measurements the paper rests on

| # | Result | Where |
| --- | --- | --- |
| D1 | **A fixed budget is 23–46% cheaper for no detectable accuracy loss**, on three of four configurations; matched seed 7781, cap 40000, n=120 | `scripts/headline_numbers.py` |
| D2 | **Budget tolerance is model-dependent and it inverts**: QwQ-32B loses 25.8 points at B=128 (65.0% against 90.8%) where Qwen3-4B loses nothing. The 32B wants 3,828 thinking tokens unbudgeted | arm 1 vs arm 2, in progress |
| D3 | **The relocation correction.** `total = reasoning × (1 + λ)`, λ measured per arm (3.5–28.5). A reasoning-token saving overstates the real one by **2.1–15.4×** | `docs/findings/answer_relocation.md`, `scripts/saving_decomposition.py` |
| D4 | Answer-channel share at the tightest budget: 94% (7B), 96% (Qwen3-4B), 89% (AIME), 94% (QwQ-32B) | as above |
| D5 | Coupling Tax decomposition fits at **mean residual 0.5 points** over five budgets, and *explains* the flatness: F_L stays 0.92–0.99 so the mixture weight barely moves | `scripts/coupling_tax_fit.py` |
| D6 | SC@4 gains **+16.7 at L4, 0.0 at L1–L3 and L5**; the earlier "all at Level 1" came from the run's stale `summary.json` (old last-trace metric) | `scripts/sc_by_difficulty.py` |
| D7 | AIME n=120: B=1024 39.2%, B=2048 42.5%, unbudgeted 44.2%. `aime2024` **is easier** than the 2022-23 split, so report them separately | `scripts/aime_n120.py` |
| D8 | 32k context made AIME **worse** (43.3% vs 50.0%, +21% tokens) | `docs/methods/budget_policy.md` |
| D9 | AIME figures: 90/90/81/82% reasoning-based savings correspond to 13/13/17/19% total — the same overstatement | `scripts/headline_numbers.py` |
| D10 | ~~MATH500 ceiling = best fixed budget (+0.0)~~ **RETRACTED** — that was n=30 with a binding cap. At n=120 the oracle is a **Pareto improvement** and sits on the frontier for every model | `docs/findings/headroom_correction.md` |

---

## Ready — highest value, in order

| # | Task | Why it matters | Where |
| --- | --- | --- | --- |
| T1 | **Rung 2: few-shot budget prompting, local, free** | Separates "cannot produce the format" from "cannot estimate its own length" — the two failure modes rung 1 alone cannot distinguish. Costs nothing but longer prompts | `--mode selfbudget --budget-fewshot-k 3`, then `scripts/selfbudget_report.py` |
| T2 | **Finish the 5090 plan** (arms 2–8) | Cross-scale test: does the flat curve survive past 7B? Arm 1 says the 32B is *less* budget-tolerant, which is already a partial answer | `scripts/arm_progress.py` |
| T3 | **Analyse the powered noise floor** when R2 lands | Turns the strongest remaining contribution from a 30-question estimate into a 120-question one | `scripts/noise_floor.py` |
| T4 | **Rung 1: selfbudget on AIME, zero-shot, verbatim prompt** | The proposal's actual test, on the benchmark with real headroom (+8.3). Queue behind the plan | `--mode selfbudget --dataset aime_combined` |
| T5 | **Audit DART-style claims with the λ correction** | DART pairs an accuracy gain with a *thinking-token* reduction — the exact pattern λ measures as overstating by 2–8×. Cheapest possible contribution: mostly analysis of published numbers | `docs/positioning/budget_prediction.md` §"the narrow angle" |

---

## The method — what makes this more than a measurement

| # | Deliverable | What it does |
| --- | --- | --- |
| M1 | **`scripts/decide.py`** — the decision procedure | Answers "does this (model, item set) need per-question estimation, or one number?" from three measurable quantities. **Falsified once already** and refined: MATH500 and AIME have equally saturated tails (0.94–1.00) and opposite verdicts, so **headroom, not tail saturation, is the deciding quantity** |
| M2 | **The relocation correction** | `total = reasoning × (1 + λ)`. λ is measurable per arm and runs 3.5–28.5. Lost three of our own measurements before we enforced it |
| M3 | **The single-sample noise floor** | Two independent single samples of the *same* question disagree **3.4–3.5%** of the time — **stable across two model families and across a cap binding 40% vs 97.5% of traces**, so it is a property of the item set and the temperature, not of the model or the regime. Our between-budget disagreement is **6.7–14.2%**, so it is not purely resampling, but the excess cannot be attributed to structure at matched budgets. **A single-sample budget table cannot separate the two**, which is how nearly all published budget tables are built |
| M4 | **The training cost ladder** | Rungs: zero-shot → few-shot → LoRA cold-start → LoRA+RL, with the stopping rule between them. Documents *why not* to train rather than leaving it as an omission |

---

## Blocked

| # | Task | Blocker |
| --- | --- | --- |
| B1 | ~~Any remote arm~~ | **RESOLVED twice.** The host was never down on 10-03 (DHCP moved .68 → .70 and ping/ARP both misled; the decisive evidence was the SSH host-key fingerprint). |
| **B2** | **All remaining 5090 arms** | **Host wedged as of 2026-10-06 06:38.** `llama-server` died on a CUDA error in graph capture after a **100× decode collapse to 0.51 tok/s** that answered `/health` and `/slots` normally throughout. It would not restart because **the launcher pipes the server's output into the same `srv.log` it writes its own Notes to**, so `Out-File` holds the file open for the server's life; a stale invocation then locks it and every later launch dies at its first `Note` *before starting anything*. Killed the stale holders and confirmed the file writable — the server still did not come up, and ssh now reaches port 22 but **times out in the handshake**, so sshd itself is wedged. **Needs someone with access to the machine.** Full detail in `docs/records/remote_5090.md` §7. |
| B3 | Pooling remote and local numbers in one table | `docs/records/remote_reproducibility.md`. Re-running a completed local arm remotely *changing only the machine* reproduced throughput (2.93×) but shifted accuracy by **three questions**. |

**What is NOT lost.** All completed remote data is local and unaffected: qwq-32b MATH500 greedy
(90.8%), qwen3.8-27b MATH500 greedy (79.2%), qwen3.8-27b MATH500 **full six-budget grid** (720/720),
and partial qwq-32b fixed (170/720 — B=128 complete, B=256 half). The remaining arms are `--resume`
safe, so the cost of the outage is the un-run records, not the completed ones.

**The paper's cross-scale requirement is already met** by qwen3.8-27b's complete grid plus the two
greedy arms; the outstanding remote work is the qwq-32b fixed grid and qwq-32b AIME, both of which
would strengthen rather than enable the claims.

---

## Not planned, with reasons

| Idea | Why not |
| --- | --- |
| **Train a length classifier** | Five precedents (AdaCtrl, When-to-Continue-Thinking, DART, the Coupling Tax's learned allocator, Zuo & Zhu). The Coupling Tax allocator already reports the number ours would be measured against: **77% of the oracle bound**. And our features permutation-test at p = 0.16–0.92 on MATH500 because L1–L3 are saturated. See `docs/positioning/budget_prediction.md` |
| **LoRA fine-tuning (rung 3)** | Not blocked technically — a 1.5B fits the 12 GB card. But there is no training path in this repo (llama.cpp serving + JSONL records), a trained model is a *different subject* needing its own baselines, and **their own paper answers the obvious question**: cold-start alone gives 63.46% on MATH vs their RL-trained 74.18%. Start it only if rung 2 shows the format is reachable but the estimate is bad. `docs/methods/training_ladder.md` |
| Small-model classifier / router | Superseded by the above. The probe still costs more than it saves (~1,600 actual vs a 1,372-token break-even) |
| 64k context on the 5090 | Measured: loads and answers, but decode collapses 6× because WDDM pages GPU memory. 32k is the real ceiling at f16 KV |

---

## Ground rules that have already prevented repeats

1. **An arm whose answer-cap rate is not comparable to its comparison arm is not a measurement.**
   Three measurements were lost to this, including an entire AIME grid.
2. **Budget labels are not costs.** A capped thinking trace's length is set by the cap. Read
   `completion_tokens`, and read the answer channel too.
3. **Aggregate figures must agree with the per-question records.** Every wrong conclusion in this
   project was caught by reading the per-question data, never by re-reading the aggregate.
4. **A 10-point effect at n=30 is three questions (p=0.278).** Four separate n=30 conclusions were
   withdrawn or halved when the sample grew, every one in the direction of the smaller sample
   overstating a clean result.
5. **Nothing running is not finished, and one sample is not a comparison.** At temperature 0.6 a
   20,000-token generation looks exactly like a hang on disk; check `/slots`, not file mtimes.
6. **Editing a script does not change a process already running it.** Two fixes were silently
   ineffective for exactly this reason.
7. **A failed liveness check is UNKNOWN, never idle.** Conflating them is how a monitor reports a
   running sweep as finished.

## Ready — one cheap gate test (assessment: DIFFICULTY_CLASSIFIER_ASSESSMENT.md)

| # | Task | Why | Cost |
| --- | --- | --- | --- |
| G1 | **Does a model's stated difficulty carry information its reasoning length does not?** Ask for a rating + solve-confidence on MATH500 **without solving**, twice, and correlate against correctness (every budget), unbudgeted reasoning length, and cap-hit rate. **Kill criterion set in advance**: unstable across repeats, or not clearly above the chosen permutation null, means the proposed difficulty→budget pipeline is dead. | A user-proposed pipeline (self-rated difficulty → fitted budget curve → mid-generation "answer now" injection) is blocked by two facts we already measured: **accuracy is non-monotone across the grid (3/7 increasing steps, 4.2-point spread against a 3.4–3.5% floor)** so there is **no turning point to fit**, and **the oracle ceiling is only +2.5 to +6.7 points**. Model-stated difficulty is the one untested feature. | ~1 h on the local 4B, no solving |

**Not doing, with reasons recorded:** the full sweep-plus-fit pipeline and the mid-generation injection.
See the assessment doc — the injection has a total confound with the difficulty arm, is unreachable in
our serving path without new engineering, and Dynamic Early Exit (training-free, 19–80% across 11
models) is the baseline it would have to beat.
