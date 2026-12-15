#!/usr/bin/env python3
"""Does capping thinking ever make a SINGLE QUESTION more expensive?

The aggregate correction shrinks savings (2.1-15.4x overstatement) but never reversed the sign in our arms.
That is an aggregate statement. Per question it may be different, and the aggregate can hide a sign reversal
in a subset -- averaging a few expensive questions against many cheap ones.

The condition, derived from S_total = 1 - (1-S_r)(1+lam1)/(1+lam0), with S_r = 1 - r_1/r_0:

    total_1 > total_0   <=>   r_1(1 + lam1) > r_0(1 + lam0)   <=>   a_1 > a_0 + (r_0 - r_1)

where a is answer tokens. So a capped trace is MORE expensive than the unbudgeted one exactly when the answer
channel grew by more than the reasoning channel shrank. That is a per-question test with no free parameters.

    python -u scripts/flip_per_question.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def load_arms(model, dataset="math500", seed=7781, cap=40000):
    """{budget or 'unbudgeted': {qid: record}} including the vLLM QwQ grid."""
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        is_osc = folder.name.startswith("osc-")
        # llama.cpp arms: one engine, one temperature. vLLM arms: the QwQ grid only.
        if is_osc:
            if not folder.name.startswith("osc-qwq"):
                continue
        else:
            if cap is not None and a.get("answer_cap") != cap:
                continue
            if a.get("temperature") != 0.6 or a.get("seed") != seed:
                continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]

        # ONLY fixed and greedy. The first version treated every non-greedy mode as fixed, which pulled in
        # the multi-sample `sc`, `adaptive`, `selfbudget` and `sysbudget` arms. Those carry FOUR samples per
        # question and produce systematically longer traces -- this project measured that separately and
        # never explained it -- so a per-question comparison against a single-sample arm is invalid.
        #
        # The damage was concrete: the 7B "B=2048" row that showed a 48% flip rate came from
        # 20261005-175510_sc_r1-distill-7b_math500, not from a fixed arm at that budget (there is none for
        # this model at seed 7781 with cap 40000). It was an arm mismatch, not a finding.
        mode = m.get("mode")
        if mode not in ("fixed", "greedy"):
            continue

        if mode == "greedy":
            per_q = {}
            for r in rows:
                per_q[str(r.get("id"))] = (
                    r.get("reasoning_tokens") or 0,
                    r.get("content_tokens") or 0,
                    (r.get("reasoning_tokens") or 0) + (r.get("content_tokens") or 0),
                )
            if len(per_q) == 120:
                arms["unbudgeted"] = per_q
            continue

        # A `fixed` run holds one arm per budget in the SAME file, so split by the row's own budget field.
        # The first version skipped every multi-budget run, which silently excluded both llama.cpp models --
        # the two with the most extreme channel ratios -- and left only the single-budget vLLM grid.
        by_budget = {}
        for r in rows:
            b = r.get("budget")
            if b is None:
                continue
            by_budget.setdefault(int(b), {})[str(r.get("id"))] = (
                r.get("reasoning_tokens") or 0,
                r.get("content_tokens") or 0,
                (r.get("reasoning_tokens") or 0) + (r.get("content_tokens") or 0),
            )
        for b, per_q in by_budget.items():
            if len(per_q) == 120:
                arms[b] = per_q
    return arms


print("=" * 100)
print("PER-QUESTION SIGN REVERSAL — does a thinking cap ever make a question cost MORE?")
print("=" * 100)
print("""
  A capped trace is more expensive than its unbudgeted counterpart exactly when

      answer_grew  >  reasoning_shrank

  which is a per-question test with no free parameters. The aggregate can hide this: a few questions that
  blow up, averaged against many that get cheaper.""")

for model, label in (("r1-distill-7b", "llama.cpp"), ("qwen3-4b", "llama.cpp"), ("qwq-32b", "vLLM grid")):
    arms = load_arms(model)
    base = arms.get("unbudgeted")
    if not base:
        print(f"\n  {model}: no unbudgeted arm")
        continue
    print(f"\n  {model}  ({label})")
    print(f"    {'budget':>8}{'n common':>10}{'flipped':>9}{'%':>7}{'sum base':>11}{'sum capped':>12}"
          f"{'aggregate':>11}")
    for b in sorted(k for k in arms if k != "unbudgeted"):
        cur = arms[b]
        shared = sorted(set(base) & set(cur))
        if len(shared) < 60:
            continue
        flips = 0
        sb = sc = 0
        for q in shared:
            r0, a0, t0 = base[q]
            r1, a1, t1 = cur[q]
            sb += t0
            sc += t1
            if a1 > a0 + (r0 - r1):
                flips += 1
        agg = 1 - sc / sb if sb else 0
        print(f"    {b:>8}{len(shared):>10}{flips:>9}{flips / len(shared):>6.0%}{sb:>11,.0f}"
              f"{sc:>12,.0f}{agg:>10.1%}")

print(f"""
{'=' * 100}
HOW TO READ

  'flipped' counts questions where the capped trace used MORE total tokens than the same question did
  unbudgeted. A non-zero count is a genuine sign reversal at the level a deployment actually experiences:
  you capped the trace and it got longer.

  'aggregate' is the saving summed over the shared questions; a positive number means the cap is still a
  net saving overall even though individual questions got worse. The two columns together are the point --
  the aggregate hides the flips, and the flips are what a per-question allocator would have to avoid.""")
print("=" * 100)
