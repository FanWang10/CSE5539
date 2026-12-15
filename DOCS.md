# Documentation Index

*The map. 29 markdown files accumulated over several sessions, several written before a result was
retracted. This says which are **current**, which are **historical records**, and which are
**superseded** — so nobody has to work it out from timestamps.*

**Read in this order:** [`README.md`](README.md) → [`TASKS.md`](TASKS.md) → this file →
[`docs/paper/main.md`](docs/paper/main.md) — **the paper itself.**

---

## Current — read these as the state of the project

| document | what it is |
| --- | --- |
| [`docs/paper/main.md`](docs/paper/main.md) | **The main paper.** Four measurements, one negative result, five verifiers. |
| [`docs/paper/tool_report.md`](docs/paper/tool_report.md) | **The tool report.** A five-check diagnostic for reasoning-length control, verdicts on five models, and how it falsified one of our own published figures. |
| [`docs/records/contributions.md`](docs/records/contributions.md) | The contributions with evidence strength, and the four measurement hazards a reader will meet. |
| [`README.md`](README.md) | Findings, results tables, progress, reproduction. **The project entry point.** |
| [`TASKS.md`](TASKS.md) | The live queue: what is running, done, ready, blocked. Both machines. |
| [`PROGRESS.md`](PROGRESS.md) | The full session record. §14 is superseded but kept, because what changed is the finding. |
| [`docs/paper/plan.md`](docs/paper/plan.md) | Section plan and the weaknesses a reviewer will find. |
| [`docs/positioning/prior_work.md`](docs/positioning/prior_work.md) | How we differ from prior work, **with each claim's verification status marked**. |
| [`docs/findings/headroom_correction.md`](docs/findings/headroom_correction.md) | Where the oracle headroom actually is, and the noise-floor result. |
| [`docs/findings/answer_relocation.md`](docs/findings/answer_relocation.md) | The channel-split mechanism — contribution 1. |
| [`docs/findings/what_to_build.md`](docs/findings/what_to_build.md) | The method decision: two candidates tested and killed, and the diagnostic that survived. |
| [`docs/findings/length_signal.md`](docs/findings/length_signal.md) | **A budget pins reasoning length and erases the length–correctness signal.** This corrected our own headline. |
| [`docs/findings/tail_vs_scale.md`](docs/findings/tail_vs_scale.md) | Does a reported **P90 reduction** cut the tail or scale everything down? Adds the **shape-statistic disclosure** to the paper. |
| [`docs/findings/saturation_mechanism.md`](docs/findings/saturation_mechanism.md) | **Is there anything to allocate?** The benchmark-saturation bound on per-question allocation, with the AIME out-of-sample test. |
| [`docs/positioning/effort_control.md`](docs/positioning/effort_control.md) | Why the frontier **trains** effort control, and what that makes of our prompt-only negative result. |
| [`docs/positioning/difficulty_classifier.md`](docs/positioning/difficulty_classifier.md) | Assessment of a proposed difficulty-classifier pipeline: what our measurements already refute, what survives, and the one-hour gate test worth running. |
| [`docs/course/compliance.md`](docs/course/compliance.md) | The course handout's criteria, one by one, and the three required sections that were missing before this check. |
| [`docs/findings/selfbudget_negative.md`](docs/findings/selfbudget_negative.md) | Prompt-only budget prediction emits no usable number, across five configurations. |
| [`docs/findings/aime_n120.md`](docs/findings/aime_n120.md) | AIME at n=120, including the source-split difficulty difference. |
| [`docs/records/remote_5090.md`](docs/records/remote_5090.md) | The second machine: setup, and **two failure classes it taught us**. |
| [`docs/methods/training_ladder.md`](docs/methods/training_ladder.md) | Why each training rung was declined, and the stopping rule. |
| [`docs/methods/osc.md`](docs/methods/osc.md) | **Running on OSC**: clusters, Slurm, GPU options, the vLLM compatibility fact, the job template, and what is still unverified. |
| [`docs/positioning/budget_prediction.md`](docs/positioning/budget_prediction.md) | The first two proposals and their published precedents. |
| [`docs/positioning/mid_reasoning_budget.md`](docs/positioning/mid_reasoning_budget.md) | The third proposal, and why it is dominated. |
| [`docs/findings/noise_floor_plan.md`](docs/findings/noise_floor_plan.md) | The four-arm design that hardened the floor. Its arms are now run. |
| [`docs/methods/pipeline.md`](docs/methods/pipeline.md) | Operator's guide: how to run the experiments on this machine. |
| [`docs/methods/experiment_design.md`](docs/methods/experiment_design.md) | What we run, on what, and why each choice was made. |

## Historical records — accurate for their date, keep their own numbers

These quote figures that have since been superseded or retracted. **That is intentional**: they are
the evidence that conclusions changed and why, which is a finding rather than an embarrassment.

| document | why historical |
| --- | --- |
| [`docs/findings/results_7b.md`](docs/findings/results_7b.md) | The n=30 mixed-seed, cap-3000 grid. Superseded by the matched-seed n=120 results in README. |
| [`docs/records/findings_log.md`](docs/records/findings_log.md) | Consolidated statement from before the retractions. |
| [`docs/methods/budget_policy.md`](docs/methods/budget_policy.md) | The design recommendation. Its "oracle ceiling equals the best fixed" advice was refuted; see HEADROOM_CORRECTION. |
| [`docs/findings/budget_floor.md`](docs/findings/budget_floor.md) | The floor sweep, with the answer-cap caveat that cost three measurements. |
| [`docs/records/pilot_results.md`](docs/records/pilot_results.md) | First runs, 1.5B and 20 questions. Marked CORRECTED internally. |
| [`docs/findings/why_lower.md`](docs/findings/why_lower.md) | The 12.4-point gap decomposition. Direction consistent, not significant. |
| [`docs/records/remote_reproducibility.md`](docs/records/remote_reproducibility.md) | Does a remote arm mean the same as a local one? Answer: throughput yes, accuracy by three questions. |
| [`PROGRESS.md`](PROGRESS.md) §14 | The three contributions as believed before §16. **Marked SUPERSEDED in place.** |
| [`HANDOFF.md`](HANDOFF.md) | A teammate handoff from 2026-10-03. Still useful for its **engineering** sections. |
| [`Baseline_Dataset.md`](Baseline_Dataset.md) | Original dataset survey. |

## Superseded or withdrawn — do not cite the numbers

| document | status |
| --- | --- |
| [`docs/findings/budget_cliff_withdrawn.md`](docs/findings/budget_cliff_withdrawn.md) | **WITHDRAWN.** Claimed a 1,024-token AIME cliff. An answer-cap artifact; the corrected measurement is the opposite. |
| [`PLAN.md`](PLAN.md) | **Its central component was falsified.** The Difficulty Estimator it specifies as the design core does not work: permutation tests p = 0.16–0.92, and a perfect clairvoyant router gains only +2.5 to +6.7 points. Kept because the gap between plan and measurement *is* the result. Opens with a warning. |
| [`docs/records/model_dataset_recommendation.md`](docs/records/model_dataset_recommendation.md) | Recommendation written around a negative result that has since been withdrawn; the dataset advice stands but the premise does not. |

---

## How to tell a current number from a retired one

Three rules, and they came from getting it wrong:

1. **Matched seed and cap.** Only arms at **seed 7781, `answer_cap` 40000** are mutually comparable.
   The older mixed-seed cap-3000 grid produced three retracted conclusions. `scripts/headline_numbers.py`
   prints the authoritative set.
2. **A number that a correction supersedes lives on in the historical layer on purpose**, but must not
   be quoted from a current document. `scripts/docs_audit.py` checks for that and reports what it finds.
3. **The superseded range for the noise floor is 5.4–13.8%.** The current figure is **3.4–3.5%**,
   measured on two model families in two budget regimes.

## The scripts that matter most

| script | what it answers |
| --- | --- |
| **`budget_diagnostic.py`** | **Is this model's length controllable, and does a budget destroy information? Five verdicts computed from the records, with the exact run named for any check that lacks data.** |
| `headline_numbers.py` | Every headline figure, matched-seed, one place. **The authority.** |
| `verify_relocation.py` | Sweeps the 4B budget grid for the overstatement range. Found it was **2.1–15.4×**, not the **2.0–8.2×** we had published. |
| `verify_contributions.py` | Re-derives every figure in the consolidation from the records. |
| `verify_paper_draft.py` | Re-derives the figures the paper adds. Found three draft errors. |
| `verify_sysbudget.py` | Re-derives the system-marker section. |
| `verify_retractions.py` | Re-derives the hazard claims, **per run rather than pooled**. |
| `decide.py` | Does this (model, item set) need per-question estimation, or one number? |
| `noise_floor.py` + `floor_regime.py` + `noise_floor_scope.py` | The floor, its regime-dependence, and its limits. |
| `rho_approach.py` | Does the answer-channel share approach the uncapped value, or jump? |
| `oracle_pareto.py` | Is a per-question oracle on the fixed-budget frontier? |
| `regime_check.py` | Did the thinking cap actually bind in this arm? |
| `sysbudget_paired.py` / `sysbudget_matched_cost.py` | Is a system-message budget marker a control, and a method? |
| `inventory.py` | All 39 completed runs, with regime. Nothing in progress is reported as a result. |
| `docs_audit.py` | Stale figures in current documents, and dead script references. |
| `audit_retraction_framing.py` | Sorts findings from bookkeeping after an edit, so framing is decided by a test rather than taste. |
| `check_links.py` | Every relative markdown link resolves. Caught the 61 links a docs/ reorganisation broke. |
| `check_control_chars.py` | No shell-injected control characters, balanced code fences, LF in every committed text file. |
| `check_sections.py` | Every §N.M reference resolves to a heading that exists. Cannot catch a reference to the wrong EXISTING section, and says so itself. |
| `saturation.py` | **Is there anything to allocate?** The benchmark-saturation bound on per-question allocation. |
| `tail_vs_scale.py` | Does a reported P90 reduction cut the tail, or scale everything down? |
| `latency_check.py` | Do tokens saved translate into time saved? Ratio ≈ 1.00, so time is a faithful proxy — energy is still unmeasured. |
| `absorption.py` | What happens to the work a cap removes: the answer-channel absorption ratio, per model. |
| `osc/check_quota.sh` | **OSC allocation and disk quota**, on a login node. See [`docs/methods/osc.md`](docs/methods/osc.md). |

## The four measurement hazards

**A retraction list is project bookkeeping; a hazard list is what a reader can use.
`scripts/audit_retraction_framing.py` sorts the dead conclusions by a single test — does the refutation
change what a READER should do, or only what WE did — and the answer is six findings against three
pieces of bookkeeping. The six findings now appear as results in the paper; the three bookkeeping items
stay in [`PROGRESS.md`](PROGRESS.md) with their old values visible. What survives here is the hazard
list:**

| hazard | how it presented | detection |
| --- | --- | --- |
| the **answer cap** truncating the condition under test | a 1,024-token budget looked like it collapsed AIME by 40 points; the cap fired on 12–18% of those generations | `truncated_by_answer_cap` per record |
| an **underpowered grid** with a binding cap | allocation looked like it had +0.0 headroom on MATH500; at n=120 with a free cap the oracle is a Pareto improvement | `oracle_pareto.py`, `regime_check.py` |
| **pooling two runs** of the same arm | a "loss" of 2.5 points that was the gap between two separate B=128 executions, not a loss against unbudgeted — the model loses **nothing** | `verify_retractions.py` asserts per-run |
| **counting an aggregate proxy** for a per-question quantity | unstable-question counts coincided across two regimes while their distributions differed (6 questions at 3/4 against 15); the count is not the floor, `mean 2p(1−p)` is | `floor_regime.py` |

**Three claims were also revised in the ordinary course of research and are not hazards**: the noise
floor (5.4–13.8% → 3.4–3.5% when properly powered), the self-consistency gain's location (L1 → L4), and
two arithmetic slips in our own side documents. All are visible in [`PROGRESS.md`](PROGRESS.md).

**Two of the four hazards were caught only by re-deriving a document from the records while writing
it**, which is why the repository ships four verifiers that recompute from `generations.jsonl` rather
than reading any `summary.json`.
