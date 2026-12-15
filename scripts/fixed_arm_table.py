#!/usr/bin/env python3
"""Per-budget cost and accuracy for a fixed-budget arm, in one table.

Written because the remote plan's 720-record fixed arms dominate its runtime, and the estimate for
them had to be replaced by a measurement as soon as one existed. The column that matters is the
ANSWER channel: a fixed arm's thinking channel is capped by construction, so its cost is set by
whatever the model writes after the cap closes, which a budget-size estimate systematically
understates.

    python -u scripts/fixed_arm_table.py                       # newest fixed qwq-32b MATH500 run
    python -u scripts/fixed_arm_table.py --dir results/<name>
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def newest(fragment: str) -> Path | None:
    cands = [d for d in (ROOT / "results").iterdir()
             if d.is_dir() and fragment in d.name and not (d / "REJECTED.md").exists()]
    return max(cands, key=lambda d: d.stat().st_mtime) if cands else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    ap.add_argument("--fragment", default="fixed_qwq-32b_math500")
    args = ap.parse_args()

    d = Path(args.dir) if args.dir else newest(args.fragment)
    if d is None or not d.exists():
        print(f"no run found for {args.fragment}")
        return
    g = d / "generations.jsonl"
    rows = [json.loads(l) for l in g.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not rows:
        print(f"{d.name}: no records yet")
        return

    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8")) if (
        d / "metadata.json").exists() else {}
    a = meta.get("args") or {}
    print(f"{d.name}")
    print(f"  model={meta.get('model')} dataset={meta.get('dataset')} mode={meta.get('mode')} "
          f"seed={a.get('seed')} cap={a.get('answer_cap')}")
    print(f"  {len(rows)} records, complete={'yes' if (d / 'summary.json').exists() else 'no'}\n")

    by = defaultdict(list)
    for r in rows:
        by[r.get("budget")].append(r)

    print(f"  {'budget':>8}{'n':>6}{'acc':>8}{'reason/q':>11}{'answer/q':>11}{'total/q':>10}"
          f"{'ans%':>7}{'sec/q':>8}{'cap':>6}{'cut':>6}")
    for b in sorted(by, key=lambda x: (x is None, x)):
        grp = by[b]
        n = len(grp)
        acc = sum(bool(r.get("correct")) for r in grp) / n
        reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in grp)
        answer = statistics.mean(r.get("content_tokens") or 0 for r in grp)
        total = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
        secs = statistics.mean(r.get("seconds") or 0 for r in grp)
        capped = sum(1 for r in grp if r.get("truncated_by_answer_cap"))
        cut = sum(1 for r in grp if r.get("finish_reason") == "length")
        share = answer / total if total else 0
        print(f"  {str(b):>8}{n:>6}{acc:>8.1%}{reason:>11,.0f}{answer:>11,.0f}{total:>10,.0f}"
              f"{share:>7.0%}{secs:>8.0f}{capped:>6}{cut:>6}")

    print()
    print("  reading: 'answer/q' is what a budget-size estimate misses. If the answer channel is")
    print("  several times the thinking budget, an arm's cost is set by the model's behaviour")
    print("  after the cap, not by the cap - which is the relocation effect measured in")
    print("  docs/findings/answer_relocation.md. 'cut' is generations stopped by max_tokens, not by the")
    print("  model, so a high value means the arm is measuring the cap.")

    # Runtime extrapolation for the remaining budgets in the plan.
    if (d / "summary.json").exists():
        print()
        print("  arm complete; use arm_progress.py for the plan-wide ETA")


if __name__ == "__main__":
    main()
