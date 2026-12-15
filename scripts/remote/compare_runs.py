#!/usr/bin/env python3
"""Compare two experiment runs question by question.

Written for the cross-machine check in docs/REMOTE_REPRODUCIBILITY.md, where the aggregate
numbers hid what was actually going on: throughput and accuracy reproduced, mean token cost
and the non-termination rate did not. An aggregate cannot tell you whether a difference is
one question or thirty, and this project has already been misled five times by an aggregate
that disagreed with its own per-question records (HANDOFF 3).

Also useful for comparing two runs of the same machine, which is how you tell sampling noise
from a real change.

    python -u scripts/remote/compare_runs.py <run-dir-A> <run-dir-B>
    python -u scripts/remote/compare_runs.py results/X results/Y --label-a local --label-b 5090
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_questions(folder: Path) -> dict:
    """id -> question-level record, ignoring errors and intermediate trace records."""
    path = folder / "generations.jsonl"
    if not path.exists():
        raise SystemExit(f"no generations.jsonl in {folder}")
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("error") or not record.get("completion_tokens"):
            continue
        # Adaptive and probe arms write several records per question; only the synthesised
        # per-question one has phase "adaptive_choice" or no phase at all.
        if record.get("phase") not in (None, "adaptive_choice"):
            continue
        out[str(record.get("id"))] = record
    return out


def pearson(xs: list, ys: list):
    if len(xs) < 3:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return (num / den) if den else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_a")
    parser.add_argument("run_b")
    parser.add_argument("--label-a", default="A")
    parser.add_argument("--label-b", default="B")
    parser.add_argument("--top", type=int, default=8, help="largest token differences to list")
    args = parser.parse_args()

    def resolve(value):
        path = Path(value)
        return path if path.is_dir() else ROOT / "results" / value

    a = load_questions(resolve(args.run_a))
    b = load_questions(resolve(args.run_b))
    shared = sorted(set(a) & set(b), key=lambda x: int(x) if x.isdigit() else x)

    print(f"{args.label_a}: {len(a)} questions   {args.label_b}: {len(b)} questions   "
          f"shared: {len(shared)}")
    if not shared:
        print("no question ids in common -- nothing to compare")
        return 1

    print()
    print(f"{'id':<6}{'lv':>3}  {'A ok':>5}{'B ok':>6}  {'A tok':>7}{'B tok':>7}{'ratio':>7}  note")
    agree = both_ok = either_ok = 0
    xs, ys = [], []
    only_a, only_b, capped = [], [], []
    for qid in shared:
        ra, rb = a[qid], b[qid]
        ta, tb = ra["completion_tokens"], rb["completion_tokens"]
        xs.append(ta)
        ys.append(tb)
        ok_a, ok_b = bool(ra["correct"]), bool(rb["correct"])
        agree += ok_a == ok_b
        both_ok += ok_a and ok_b
        either_ok += ok_a or ok_b
        notes = []
        if ok_a and not ok_b:
            notes.append(f"only {args.label_a} solved")
            only_a.append(qid)
        if ok_b and not ok_a:
            notes.append(f"only {args.label_b} solved")
            only_b.append(qid)
        if ra.get("finish_reason") == "length" or rb.get("finish_reason") == "length":
            which = [n for n, r in ((args.label_a, ra), (args.label_b, rb))
                     if r.get("finish_reason") == "length"]
            notes.append("hit the token cap: " + ",".join(which))
            capped.append(qid)
        level = ra.get("level") if ra.get("level") is not None else "-"
        print(f"{qid:<6}{str(level):>3}  {str(ok_a):>5}{str(ok_b):>6}  {ta:>7,}{tb:>7,}"
              f"{tb / ta if ta else float('nan'):>7.2f}  {'; '.join(notes)}")

    n = len(shared)
    print()
    print("=== agreement ===")
    print(f"  same outcome            {agree}/{n}  ({agree / n:.0%})")
    print(f"  solved by both          {both_ok}")
    print(f"  solved by exactly one   {n - both_ok - (n - either_ok)}"
          f"   ({args.label_a} only: {len(only_a)}  {args.label_b} only: {len(only_b)})")
    print(f"  solved by neither       {n - either_ok}")
    if only_a:
        print(f"  lost by {args.label_b}: {', '.join(only_a)}")
    if only_b:
        print(f"  gained by {args.label_b}: {', '.join(only_b)}")

    print()
    print("=== token cost ===")
    print(f"  mean {args.label_a:<10} {statistics.mean(xs):>9,.0f}")
    print(f"  mean {args.label_b:<10} {statistics.mean(ys):>9,.0f}"
          f"   ratio {statistics.mean(ys) / statistics.mean(xs):.2f}")
    print(f"  median ratio (per question) {statistics.median([y / x for x, y in zip(xs, ys) if x]):.2f}")
    print(f"  paired difference           {statistics.mean([y - x for x, y in zip(xs, ys)]):>9,.0f}")
    r = pearson(xs, ys)
    print(f"  Pearson r (token counts)    {r:.3f}" if r is not None else "  Pearson r: n too small")
    if capped:
        print(f"  questions hitting the token cap in either run: {', '.join(capped)}")

        # The aggregate gap is often concentrated in the handful of questions that did not
        # terminate on one machine. Separating them is the difference between "the machines
        # disagree about cost" and "the machines agree about cost and disagree about whether
        # the hardest questions stop at all" -- two very different claims.
        kept = [q for q in shared if q not in set(capped)]
        if kept:
            xa = [a[q]["completion_tokens"] for q in kept]
            xb = [b[q]["completion_tokens"] for q in kept]
            print()
            print(f"=== excluding the {len(capped)} capped question(s): {len(kept)} left ===")
            print(f"  mean {args.label_a:<10} {statistics.mean(xa):>9,.0f}")
            print(f"  mean {args.label_b:<10} {statistics.mean(xb):>9,.0f}"
                  f"   ratio {statistics.mean(xb) / statistics.mean(xa):.3f}")
            print(f"  paired difference           "
                  f"{statistics.mean([y - x for x, y in zip(xa, xb)]):>9,.0f}")

    print()
    print(f"=== {args.top} largest token differences ===")
    ranked = sorted(shared, key=lambda q: abs(b[q]["completion_tokens"] - a[q]["completion_tokens"]),
                    reverse=True)
    for qid in ranked[:args.top]:
        ta, tb = a[qid]["completion_tokens"], b[qid]["completion_tokens"]
        print(f"  {qid:<6} L{a[qid].get('level')}  {ta:>7,} -> {tb:>7,}  "
              f"({tb - ta:+,})  ok {bool(a[qid]['correct'])}->{bool(b[qid]['correct'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
