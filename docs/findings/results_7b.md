# Primary Model Results — DeepSeek-R1-Distill-Qwen-7B on MATH500

*30 questions, stratified across MATH levels 1–5 (6 per level), temperature 0.6, ctx 16384,
KV f16. Config chosen by measurement — see `docs/PILOT_RESULTS.md` §0 for why the KV cache must
not be quantized.*

> **Status: pilot scale.** 30 questions is enough to see structure and not enough to publish.
> The budget grid below is complete; the SC@N and adaptive arms were still running.

---

## 1. The fixed-budget grid is flat, and that is the finding

| arm | traces | accuracy | tok/query | answered | length-finish |
| --- | --- | --- | --- | --- | --- |
| greedy, unbudgeted | 1 | 80.0% | 3,559 | 90% | 10% |
| fixed B=1024 | 1 | 80.0% | **1,510** | 100% | 0% |
| fixed B=2048 | 1 | 80.0% | 1,903 | 100% | 0% |
| fixed B=4096 | 1 | 80.0% | 1,928 | 100% | 0% |
| SC@N=4, B=2048 | 4 | **83.3%** | 7,772 | 100% | 0% |

### Per level, including SC@N

| level | fixed B=1024 | SC@N=4 | SC accuracy gain | SC cost multiplier |
| --- | --- | --- | --- | --- |
| L1 | 83% @ 1,328 | 100% @ 6,386 | +17 | 4.8× |
| L2 | 100% @ 866 | 83% @ 5,345 | −17 | 6.2× |
| L3 | 100% @ 1,669 | 100% @ 7,084 | 0 | 4.2× |
| L4 | 67% @ 1,624 | 67% @ 8,488 | 0 | 5.2× |
| L5 | 50% @ 2,064 | 50% @ 11,559 | 0 | 5.6× |

**All of SC@N's aggregate advantage comes from Level 1.** At L4 and L5 — the levels where
accuracy is actually scarce — four traces at 5× the compute changed **nothing**. It even lost 17
points at L2 while spending 6.2× as much.

So the aggregate "+3.3 points for 5× the compute" is misleading on its own. The honest reading is
worse than the aggregate suggests: **consensus is not fixing the failures that matter.** Those
failures are systematic — the model reaches the same wrong answer by the same route each time, so
majority voting ratifies it. That is precisely the failure mode early stopping should target
instead: stop paying for four identical wrong attempts.

**Every single-trace arm scores exactly 80%** while cost ranges from 1,510 to 3,559 tokens per
query. Unbudgeted generation costs **2.4× more than B=1024 for precisely the same score** — the
overthinking premise, measured directly, and cleaner than the 1.5B result because it is flat
rather than noisy.

**Self-consistency is a poor trade here.** SC@N=4 reaches 83.3% against 80% for the best single
trace, at 7,772 tokens per query versus 1,510 — **3.3 accuracy points for 5.1× the compute**, or
roughly **1,900 extra tokens per point gained**, and as §2 shows those points come entirely from
Level 1 rather than from the levels that are actually failing.

Consequence for the framing: **"adaptive allocation beats a fixed budget" is not supported** —
B=1024 already captures everything a single trace can get. The defensible claim is that a small
fixed budget suffices and the interesting problem is choosing it per question instead of guessing,
so the value of adaptivity is *not needing to know B in advance*.

### The comparison gap that must be closed before any adaptive claim

The allocator mostly selects **B=1024**, but the only completed multi-trace control is SC@N at
**B=2048**. The adaptive arm therefore cannot yet be separated from plain self-consistency at its
own budget — any advantage it shows could be trace ensembling rather than allocation. A matched
`--mode sc --budget 1024` control is stage 3b of `scripts/suite_phase2.ps1`. Until it exists,
**no adaptive claim should be made**, and the same caution applies to the pending
`--ablate alloc-only` arm.

This caveat applies to §4b, which reports a positive adaptive result. The trace-count reduction
there is robust — it is measured directly and does not depend on the control. The **accuracy**
advantage does depend on it.

### Note: two accuracy figures changed as grading improved

Both earlier values were wrong, in opposite directions, and both are worth recording because they
show how much a grader can move a conclusion:

| quantity | first reported | after metric fix | after grader fix | correct value |
| --- | --- | --- | --- | --- |
| 1.5B SC@N=4 | 65% | 80% | 80% | **80%** |
| 7B SC@N=4 | 86.2% → 82.8% | 80% | 83.3% | **83.3%** |

The first error was scoring SC from the *last trace's* correctness instead of the majority vote.
The second was a normalizer that failed on LaTeX text wrappers and on a leading `x \in`, so
`[-2, 7]` was marked wrong against `x \in [-2,7]`. Both are fixed, and
`scripts/verify_sc_metric.py` now recounts the vote independently of `analyze.py` while
`scripts/audit_grading.py` bounds what grading can still be missing.

---

## 2. Where the compute goes — per level

| level | greedy | B=1024 | B=2048 | B=4096 |
| --- | --- | --- | --- | --- |
| L1 | 100% @ 1,930 | 83% @ 1,328 | 100% @ 1,451 | — |
| L2 | 83% @ 936 | 100% @ 866 | 83% @ 1,127 | — |
| L3 | 100% @ 2,385 | 100% @ 1,669 | 100% @ 1,840 | — |
| L4 | 67% @ 2,184 | 67% @ 1,624 | 67% @ 2,377 | — |
| L5 | **50% @ 10,361** | 50% @ 2,064 | 50% @ 2,719 | — |

Aggregated over all three budgets (18 question-observations per level):

| level | accuracy | mean tokens |
| --- | --- | --- |
| L1 | 94% | 1,398 |
| L2 | 89% | 1,119 |
| L3 | 100% | 1,823 |
| L4 | 67% | 2,132 |
| L5 | **50%** | 3,170 |

Two robust facts:

1. **L1–L4 accuracy barely moves across arms while cost varies up to 3×.** Budget policy has
   almost no effect on easy questions; the model is either capable of them or not.
2. **L5 greedily burns 10,361 tokens for 50%** — 5–9× the cost of L2 for worse accuracy. Three of
   its six questions ran to the 16,384-token context limit and produced no answer. Every failure
   in the greedy arm is L4 or L5.

So the compute is being spent on exactly the questions it cannot fix. That is the real target for
early stopping: not shaving tokens off L1, but cutting the 10k-token dead ends at L5.

---

## 3. Answer-channel blowup is present and measurable

`answer_cap` fired on **0%** of unbudgeted runs and **14%** of the fixed-budget runs. When a
budget forces commitment before the model has finished reasoning, it does not answer briefly — it
keeps generating into the answer channel.

This is the mechanism to report, and the reason a naive "just cap the thinking" policy can
*increase* total cost. `scripts/analyze.py` renders the full evidence table to
`results/analysis/overthinking.md`.

## 4. Per-question overthinking: the budget barely moves any individual question

The proposal asks for an overthinking rate. The fixed-budget grid answers it as a **paired**
comparison, because every budget ran the same 30 questions. `scripts/overthinking_analysis.py`.

| category | questions | share |
| --- | --- | --- |
| correct at every budget | **23** | 77% |
| wrong at every budget (capability limit) | **5** | 17% |
| **correct at 1024, wrong at 4096** | **1** | 3% |
| wrong at 1024, correct at 4096 | **1** | 3% |

**Only 2 of 30 questions change outcome across a 4× budget range.** The other 28 are unaffected in
either direction. Net compute moved is actually *negative* — more thinking saved 1,296 tokens on
one question while wasting 775 on another — so on this sample extra budget is closer to pure waste
than to harm.

Two consequences that matter more than the aggregate:

1. **There is no budget at which the five unsolved questions become solvable.** They are wrong at
   1024, at 2048 and at 4096. A difficulty-adaptive allocator therefore has almost nothing to
   allocate *for*: raising the budget cannot fix them, and lowering it cannot break the 23 that are
   already right at every level.
2. **Four of the five are also failed by unbudgeted generation.** `7`, `383`, `425` and `96` are
   wrong under greedy decoding too, and `1`, `96` and `425` burned the full 16,384-token context
   without producing an answer there. Two different regimes — one that thinks without limit and one
   capped at three different budgets — agree on most of which questions are unsolvable, which is
   evidence the limit is the model rather than the budget policy. The overlap is not exact
   (`184` is wrong only under a cap, `318` is wrong only at 2048 and above), so the claim is that
   the two regimes largely agree, not that they agree perfectly.

This is the cleanest available justification for the negative result. It is not that the
allocation policy was tuned badly; it is that **the budget is nearly irrelevant per question**,
which is also exactly why the permutation test could not establish a difficulty signal.

---

## 5. Is there any headroom for per-question allocation? (oracle bounds)

Offline analysis, no GPU needed, because every arm reuses the same question ids and outcomes can
be paired. `scripts/oracle_allocation.py`. Restricted to the **17 questions every arm answered**,
so the comparison is genuinely paired.

| arm | n | accuracy | tok/query |
| --- | --- | --- | --- |
| **fixed B=1024** | 17 | **88.2%** | **1,265** |
| fixed B=2048 | 17 | 82.4% | 1,558 |
| fixed B=4096 | 17 | 82.4% | 1,559 |
| greedy, unbudgeted | 17 | 82.4% | 1,704 |
| adaptive B=1024 | 17 | 82.4% | 4,651 |
| SC@N=4 B=2048 | 17 | 88.2% | 6,591 |

Bounds computed from the same pairings:

| bound | value |
| --- | --- |
| accuracy ceiling (questions some arm solved) | 94.1% (1 of 17 never solved by anything) |
| cost of the cheapest **working** budget per question | 1,352 tok/query |

### Finding: the fixed-budget family has no cost headroom

**Perfect per-question allocation is not cheaper than the best fixed budget** — 1,352 versus
1,265 tok/query, i.e. **−6.9%**. The reason is mundane and decisive: `B=1024` already sits at the
cheap end of the budget grid, so choosing the cheapest *working* budget per question cannot beat
always choosing the cheapest budget outright. Per-question allocation can only pay when the cheap
budget fails on some questions and the expensive one succeeds — and here `B=1024` is also the most
accurate arm.

The only headroom is in **accuracy**: 94.1% is reachable in principle against 88.2% observed, so
about **5.9 points** are theoretically available. But capturing them is not an allocation problem —
the single question no arm ever solved is a capability limit, not a budget limit.

> **Caveats.** 17 paired questions, one run per arm, no error bars. The adaptive arm was still
> running when this was computed, so its row may move; the fixed-budget rows are final. And the
> comparison uses total tokens per question, which is the figure a deployment pays.

### What this means for the paper

> **This section has been revised twice.** An early version concluded "a fixed budget is already
> near-optimal, the macro layer has no room" from a mis-scored adaptive arm. A second version
> swung to "adaptive is a Pareto improvement" from the same arm measured mid-run at 24 of 30
> questions. Both were artifacts. §4b now carries the final numbers and they are negative.

With the adaptive arm measured properly, the three findings line up consistently:

1. **Within the fixed-budget family there is nothing to gain.** Every single-trace budget scores
   80% while cost varies 2.4×. The cheap budget is as accurate as the expensive ones — the
   overthinking result.
2. **Per-question allocation does not beat a fixed budget here.** Adaptive ties at 80% for 4.8×
   the tokens, and its worst group (B=3072, four questions) burns 19,886 tokens each for 25%.
   The permutation test already said the difficulty signal is not established on this benchmark;
   this is what that looks like when acted on.
3. **Early stopping cuts traces but not tokens.** It fired on 90% of questions and drew 2.4 traces
   against SC@N's 4.0 — a real 40% reduction — but adaptive's per-trace cost is 46% higher, so the
   token total is unchanged.

So the defensible paper is a **measurement and negative-results paper** with one genuinely new
mechanism finding:

- A faithful overthinking measurement on a controlled local stack, including the flat accuracy
  curve against budget and the answer-channel blowup.
- **Consensus does not pay on competition math**: SC@N costs 5.1× and gains 3.3 points, all of it
  at Level 1, and gains *nothing* at L4 and L5 where accuracy is scarce.
- **A training-free difficulty estimator cannot be calibrated on a benchmark the model already
  solves 80–90% of**, demonstrated with a permutation test rather than asserted.
- **Per-question allocation can be worse than a fixed budget** when the signal is noise, with the
  B=3072 group as a concrete, quantified failure.
- Early stopping works as a *trace* reduction and fails as a *token* reduction, for an
  identifiable reason (probe overhead and larger per-question budgets).

That is a legitimate contribution: it tells a reader when not to bother, and it explains why in
each case. It is also the outcome the falsification criteria in `docs/EXPERIMENT_DESIGN.md` were
written to allow.

### 4b. The adaptive arm — final result, and it is negative

All 30 questions completed. Earlier readings of this arm were taken mid-run and were
**optimistic**; these are the final numbers.

| arm | n | accuracy | tok/query | tok/trace | traces |
| --- | --- | --- | --- | --- | --- |
| **fixed B=1024** | 30 | **80.0%** | **1,510** | 1,510 | 1.0 |
| fixed B=2048 | 30 | 80.0% | 1,903 | 1,903 | 1.0 |
| fixed B=4096 | 30 | 80.0% | 2,372 | 2,372 | 1.0 |
| greedy, unbudgeted | 30 | 80.0% | 3,559 | 3,559 | 1.0 |
| SC@N=4 | 30 | 83.3% | 7,772 | 1,943 | 4.0 |
| **adaptive** | 30 | **80.0%** | 7,312 | 2,845 | 2.4 |

**The adaptive arm ties the fixed budget on accuracy and the greedy baseline on everything else,
while costing 4.8× the cheapest fixed budget.** It is not a Pareto improvement; it is dominated.
Whatever early stopping saves in trace count, the probe overhead and the allocator's choices give
back.

Early stopping **did work as designed**: it fired on 27 of 30 questions and drew 2.4 traces
instead of 4.0 — a **40% trace reduction** against SC@N. That is a real, measured effect. It simply
does not translate into a token saving, because adaptive's per-trace cost is **2,845 against
SC@N's 1,943** (46% higher): the probe is charged to it and the allocator sends its hardest
questions to its largest budgets.

### Where the allocation actually goes wrong

| allocated budget | questions | accuracy | mean tok/query |
| --- | --- | --- | --- |
| 512 | 1 | 100% | 908 |
| 1024 | 17 | 82% | 4,651 |
| 2048 | 8 | 100% | 7,481 |
| **3072** | **4** | **25%** | **19,886** |

**The four questions sent to B=3072 consumed 19,886 tokens each for 25% accuracy — 13% of the
question set absorbing 36% of the entire compute budget for almost no correct answers.**

That single group explains the negative result. And it is not a tuning problem alone: it is the
estimator being wrong on four questions in a way that is invisible without the outcomes. The
allocator gave its largest budgets to questions it went on to fail, which is exactly the failure
mode the permutation test warned about — the difficulty signal is not statistically established on
this benchmark, so the allocation is a coin flip that happens to be expensive on the hard end.

**Honest summary.** Per-question allocation from a single rollout does not beat a fixed budget on
MATH500. Early stopping cuts traces but does not cut tokens. §5 confirms the allocator half
directly: allocation alone is worse than the fixed budget on both axes, and the arm cannot even be
run as designed because no probe budget is both non-saturating and reusable. The method's value, if
any, is confined to the trace reduction.

> **A bug that made this arm look better than it is, twice.** The probe is recorded at
> `probe_budget` (4096) while traces are recorded at the allocated `B_i`. The analyzer split runs
> by budget (needed for the multi-budget `fixed` arm), which separated a question's probe from its
> traces; the probe-branch test then failed and the question was scored by summing trace records
> *on top of* the choice record that already totalled them. Intermediate readings of this arm were
> 2,383 and then 7,685 tok/query, and at 24 of 30 questions it appeared to be a Pareto improvement
> at 87.5%. **All three were artifacts.** The branch is now keyed on the choice record and
> adaptive runs are never split by budget; 7,312 tok/query at 80.0% is the correct figure.
>
> The lesson worth keeping: an in-flight run is not a result. The interim reading was not merely
> noisy, it pointed the opposite way from the final one.

---

## 6. The attribution test: allocation alone, and why it cannot be run cleanly

`--ablate alloc-only` draws one trace per question with the budget chosen by the allocator from
that same rollout — no probe overhead, no consensus, no early stopping. It is the test that says
whether per-question allocation contributes anything. **Two configurations were run and both are
rejected, for different reasons, and together they answer the question by elimination.**

### Pass 1 — probe at 4096: nothing was ever reused

Read 83.3% at 4,430 tok/query, which would have looked like a good result. Inspection showed
`reused=0` for all 30 questions: every allocation was 512–3072, so a 4096-budget probe was never
reusable and each question generated a **second** trace. Those traces ran to a mean of **2,130
reasoning tokens against a nominal `B=1024`**, so the budget label did not describe the cost.

It measured a fixed ~4,096-token generate — a fixed-budget run wearing an allocation label.

### Pass 2 — probe at 1024: the signal saturates

28 of 30 probes hit the 1024 ceiling exactly, so the allocator assigned `B=1024` to **29 of 30**
questions. The allocation carries no information.

### The two failures together are the finding

| | probe high enough not to saturate | probe low enough to be reusable |
| --- | --- | --- |
| budget | 4,096 | 1,024 |
| signal | usable in principle | **saturated, degenerate** |
| reuse | **zero — pays double** | high |

**There is no probe budget that satisfies both on this model and benchmark.** The arm cannot be
run as designed, and that is a result about the method rather than about the implementation: a
single rollout can only inform the allocation if it runs long enough to differentiate questions,
and if it runs that long it is no longer cheap enough to reuse.

### Clean comparison at a shared budget label

| arm | n | accuracy | tok/query | reasoning tok | answer tok | answer-cap |
| --- | --- | --- | --- | --- | --- | --- |
| **fixed B=1024** | 30 | **80.0%** | **1,510** | 888 | 616 | — |
| alloc-only, probe 1024 | 30 | 76.7% | 1,636 | 967 | 666 | 33% |
| fixed B=2048 | 30 | 80.0% | 1,903 | — | — | — |
| fixed B=4096 | 30 | 80.0% | 2,372 | — | — | — |

Per-question allocation from a single rollout is **worse on both axes** than the fixed budget it
would replace: −3.3 points for +8% tokens. That is consistent with the permutation test showing
the signal is not established.

### One mechanism observation that survives

`answer_cap` fired on **0%** of unbudgeted runs and **33%** of B=1024 runs. Unbudgeted, the model
thinks longer and answers in 616 tokens; capped, it answers in 666 and hits the cap a third of the
time. **A thinking cap shifts generation from the thinking channel toward the answer channel** —
the answer-channel blowup seen from the other side, and a caveat on any "budgeting reduces cost"
claim: it may only be relocating the tokens.

---

## 7. What is still missing

Everything on this list is a **remaining experiment**, not a missing measurement. The four main
arms and the allocator ablation are all complete.

- The **matched SC@N control at B=1024** (stage 3b). The allocator mostly picks B=1024 while the
  completed SC@N control used B=2048, so the adaptive arm's accuracy cannot yet be separated from
  plain self-consistency at its own budget. Given §4b and §5 the expected answer is that they are
  equivalent, but it should be measured rather than assumed.
- The **no-early-stop ablation**, stopped mid-run to prioritise the allocator test. It would show
  whether consensus alone accounts for the adaptive arm's accuracy.
- The **step-level stopping arm** (`--stop-signal consensus+entropy`), implemented and not yet run.
- The **online uncertainty gate** (`scripts/run_adaptive_online.py`), implemented and not yet run.
  It is the only runner that can escalate a question's budget after seeing low consensus.
- The **second model family** (Qwen3-4B, 8B), measured and ready.
- **Phase 3: the hard sets** (AMC23, AIME 2024), where the signal test must be re-run.
- **Nothing about the difficulty signal is claimed.** The permutation test
  (`scripts/test_signal_significance.py`) shows no feature direction is statistically established
  on MATH500 — with 1–3 unsolved items there is no outcome variance to learn from. Phase 3 moves
  the test to AMC23 and AIME 2024, where the model fails often enough to answer the question.
  Until that runs, treat the allocator as unvalidated and attribute no result to it.
- **Error bars.** One run per configuration at temperature 0.6 is not enough to separate L4's 67%
  from a different 67%.

---

## 8. Reproducing

```powershell
pwsh -NoProfile -File scripts/suite_7b.ps1          # the arms
python -u scripts/analyze.py                        # question-level tables
python -u scripts/overthinking_analysis.py          # the per-question pairs in section 4
python -u scripts/plot_pareto.py                    # results/analysis/pareto_*.svg
python -u scripts/oracle_allocation.py              # the bounds in section 5
python -u scripts/verify_sc_metric.py               # independent recount of the SC vote
python -u scripts/audit_grading.py                  # bounds the grading limitation
python -u scripts/test_signal_significance.py       # permutation test on the signal
python -u scripts/validate_signal.py                # AUC, for context on the permutation test
```

Every run is a timestamped directory under `results/` holding `metadata.json`, `summary.json`
and a `generations.jsonl`. The JSONL files are gitignored because they are large and
regenerable, so a fresh clone has the summaries and the rendered analysis but not the raw
traces; re-running the suite regenerates them.
