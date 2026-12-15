#!/usr/bin/env python3
"""When a thinking budget cuts reasoning by X, how much of X comes back in the answer channel?

The claim under test: "you are not saving thinking, you are saving relocation". Taken literally that
would mean the answer channel absorbs the whole cut and total cost is unchanged. It does not -- total
cost DOES fall -- so the useful question is the ABSORPTION RATIO:

    absorbed = increase in answer tokens
    released = decrease in reasoning tokens
    ratio    = absorbed / released

ratio = 1 means the cut is fully relocated (no real saving); ratio = 0 means it is fully real.
The current script is written to measure this per arm and then to state the algebraic identity, so a
reader can see exactly why the ratio is below 1 and whether a different design could push it lower.

    python -u scripts/absorption.py
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED, CAP = 7781, 40000


def arms(model, dataset="math500"):
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != SEED or a.get("answer_cap") != CAP:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return {k: v for k, v in out.items() if len(v) >= 40}


def mean(recs, key):
    return statistics.mean(r.get(key) or 0 for r in recs)


print("=" * 100)
print("ABSORPTION: how much of a reasoning cut comes back as answer tokens?")
print("=" * 100)
print("""
  absorbed = answer_tokens(budgeted) - answer_tokens(unbudgeted)
  released = reasoning_tokens(unbudgeted) - reasoning_tokens(budgeted)
  ratio    = absorbed / released

  1.00 = the cut is fully relocated, total cost unchanged
  0.00 = the cut is fully real
  Anything between is a PARTIAL saving, and that is what we measure.""")

for model in ("qwen3-4b", "r1-distill-7b", "r1-distill-7b-q6k", "qwen3.8-27b", "qwq-32b"):
    A = arms(model)
    if "unbudgeted" not in A or len(A) < 2:
        continue
    base = A["unbudgeted"]
    br, ba = mean(base, "reasoning_tokens"), mean(base, "content_tokens")
    bt = mean(base, "completion_tokens")
    print(f"\n### {model}   unbudgeted: reasoning {br:,.0f} + answer {ba:,.0f} = total {bt:,.0f}"
          f"   (n={len(base)})")
    print(f"  {'budget':>8}{'reason':>9}{'answer':>9}{'total':>9}{'released':>10}{'absorbed':>10}"
          f"{'ratio':>8}{'real saving':>13}")
    for b in sorted(k for k in A if k != "unbudgeted"):
        recs = A[b]
        if len(recs) < 40:
            continue
        r_, a_, t_ = mean(recs, "reasoning_tokens"), mean(recs, "content_tokens"), \
            mean(recs, "completion_tokens")
        released = br - r_
        absorbed = a_ - ba
        ratio = absorbed / released if released > 0 else float("nan")
        real = 1 - t_ / bt
        print(f"  {b:>8}{r_:>9,.0f}{a_:>9,.0f}{t_:>9,.0f}{released:>10,.0f}{absorbed:>10,.0f}"
              f"{ratio:>8.2f}{real:>12.1%}")

print(f"\n{'=' * 100}")
print("WHY THE RATIO IS BELOW 1, AS AN IDENTITY")
print("""  Let R = unbudgeted reasoning, A = unbudgeted answer, r = reasoning under a cap b.
  A trace needs L = R + A total units of work. Under a shared cap the reasoning is min(L, b) and the
  answer channel is L - min(L, b) plus the trace's own answer length. So:

      total(b) = min(L, b) + (L - min(L, b)) = L          for traces ABOVE the cap
      total(b) = L                                        for traces BELOW the cap

  which says the trace's TOTAL is roughly preserved -- the work happens either way -- and the budget
  only decides WHICH CHANNEL PAYS FOR IT.

  That is why the ratio sits where it does and why the saving is real but bounded: the budget moves
  work out of a cheap channel into an expensive one, and the total falls only to the extent that
  thinking tokens are genuinely ELIMINATED rather than rewritten as answer tokens. K3's own report
  separates the two populations: the relocatable part (redundant re-derivation, "Wait/Actually"
  loops) can be eliminated, while the necessary part just moves.

  The frontier's answer is therefore not a tighter shared cap but a TRAINED behaviour:
    - Kimi K3 overrides the reward with -1 when a trajectory exceeds tau * b0(x) and anneals tau
      (arXiv:2607.24653), which teaches the model to stop rather than to relocate;
    - an independent post-training run makes length modulate only the penalty on WRONG answers, so
      long CORRECT reasoning keeps its reward.
  Both attack the redundant population instead of shifting it into the answer channel.""")

print(f"\n{'=' * 100}")
print("WHAT WOULD ACTUALLY LOWER THE RATIO, AND WHAT WE CAN TEST")
print("""  The identity above says the ratio is set by how much of the thinking is REDUNDANT. A design that
  lowers it needs one of:

  (a) eliminate redundancy at a FIXED budget, so the cap never binds -- this is training, which we
      declined with a stated rule (docs/methods/training_ladder.md).
  (b) cap the channels SEPARATELY, so relocated work cannot hide in an uncapped answer channel.
      Elastic Reasoning (arXiv:2505.05315) does exactly this and reports solution length staying
      "relatively stable" across a range of thinking budgets -- the precondition for the ratio to
      approach 0.
  (c) force the answer at a budget, which is the system-marker route we measured: it obeys the
      DIRECTION but overshoots 16.5x, so it cannot set either channel.

  (b) is the one we can test with what we have, and it is the natural control for this whole result:
  if the answer channel is capped at its unbudgeted mean, relocation has nowhere to go, and the
  total-token saving from a tight thinking budget should jump. That is a single cheap arm on the
  local 4B -- the same servers, the same questions, the answer cap set just above A instead of 40000.""")

# How much headroom is there for (b)? Quantify the prize before proposing the run.
A = arms("qwen3-4b")
if "unbudgeted" in A:
    base = A["unbudgeted"]
    ba = mean(base, "content_tokens")
    bt = mean(base, "completion_tokens")
    bt_r = mean(base, "reasoning_tokens")
    print(f"\n  the prize, on qwen3-4b: unbudgeted answer averages {ba:,.0f} tokens, so a shared")
    print(f"  budget that binds reasoning at 128 currently spends {mean(A[128], 'content_tokens'):,.0f}"
          f" answer tokens.")
    print(f"  if the answer channel were capped near its unbudgeted mean ({ba:,.0f}), the arm could")
    print(f"  not spend more than that, so its total would fall from {mean(A[128], 'completion_tokens'):,.0f}"
          f" to roughly {128 + ba:,.0f}")
    print(f"  -- i.e. a saving of {1 - (128 + ba) / bt:.0%} instead of "
          f"{1 - mean(A[128], 'completion_tokens') / bt:.0%}.")
    print(f"  ACCURACY IS THE QUESTION, not the arithmetic: capping the answer channel is exactly the")
    print(f"  hazard from section 8 that cost us three measurements. The arm must count")
    print(f"  truncated_by_answer_cap per record, and any truncated record is a failed measurement.")
print("=" * 100)
