#!/usr/bin/env python3
"""Progress and ETA for the remote big-model plan.

Written because the first qwq-32b greedy generation ran past 20,000 tokens, which makes the
per-arm ETA very different from a naive estimate and worth watching properly.

Reports per arm: records done, accuracy, mean/median/max completion tokens, decode seconds, the
share of generations that ran long, and an ETA from the observed rate. Reads only finished
records, so the in-flight generation is invisible here - which is why it also prints the file's
staleness, since a long generation looks identical to a stall from the file alone.

    python -u scripts/arm_progress.py
    python -u scripts/arm_progress.py --watch 300
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# The arms the remote plan runs, in plan order, with how many records each should produce.
PLAN = [
    ("greedy_qwq-32b_math500", "qwq-32b MATH500 greedy", 120),
    ("fixed_qwq-32b_math500", "qwq-32b MATH500 fixed 6 budgets", 720),
    ("greedy_qwen3.8-27b_math500", "qwen3.8-27b MATH500 greedy", 120),
    ("fixed_qwen3.8-27b_math500", "qwen3.8-27b MATH500 fixed 6 budgets", 720),
    ("greedy_qwq-32b_aime_combined", "qwq-32b AIME greedy", 120),
    ("fixed_qwq-32b_aime_combined", "qwq-32b AIME fixed 3 budgets", 360),
]


def newest_dir(fragment: str) -> Path | None:
    """Newest non-rejected run directory whose name contains the fragment."""
    cands = []
    for d in RESULTS.iterdir():
        if not d.is_dir() or fragment not in d.name:
            continue
        if (d / "REJECTED.md").exists():
            continue
        cands.append(d)
    return max(cands, key=lambda d: d.stat().st_mtime) if cands else None


def report(watch: int | None):
    print(f"=== remote big-model plan  ({datetime.now():%Y-%m-%d %H:%M}) ===\n")
    total_done = total_want = 0
    rates = []
    for fragment, label, want in PLAN:
        d = newest_dir(fragment)
        if d is None:
            print(f"  {label:<34} not started")
            total_want += want
            continue
        g = d / "generations.jsonl"
        if not g.exists():
            print(f"  {label:<34} {d.name}  no records yet")
            total_want += want
            continue
        rows = [json.loads(l) for l in g.read_text(encoding="utf-8").splitlines() if l.strip()]
        n = len(rows)
        total_done += n
        total_want += want
        if not rows:
            continue
        toks = [r.get("completion_tokens") or 0 for r in rows]
        secs = [r.get("seconds") or 0 for r in rows]
        acc = sum(bool(r.get("correct")) for r in rows) / n
        stale = (time.time() - g.stat().st_mtime) / 60
        done = (d / "summary.json").exists()
        long_share = sum(1 for t in toks if t > 10000) / n

        print(f"  {label:<34} {n:>4}/{want}  acc={acc:>6.1%}  "
              f"{'DONE' if done else f'stale {stale:>5.1f} min'}")
        print(f"      tokens: mean {statistics.mean(toks):>8,.0f}  median "
              f"{statistics.median(toks):>8,.0f}  max {max(toks):>8,}  "
              f">10k: {long_share:>5.1%}")
        print(f"      seconds: mean {statistics.mean(secs):>7.0f}  max {max(secs):>7.0f}  "
              f"tok/s {statistics.mean(toks) / max(statistics.mean(secs), 1e-9):>5.1f}")
        if not done and n >= 5:
            per_q = statistics.mean(secs)
            eta_h = (want - n) * per_q / 3600
            rates.append(eta_h)
            print(f"      ETA for this arm at the observed rate: {eta_h:>5.1f} h")
        print()

    print(f"  plan total: {total_done}/{total_want} records")
    if rates:
        print(f"  remaining arms' ETAs sum to roughly {sum(rates):.1f} h (arms not yet started "
              f"are not included)")
    print()
    print("  NOTE a long generation is indistinguishable from a stall by the file alone. The")
    print("  staleness column is the file's age; check the server log for n_gen growth before")
    print("  concluding a hang. The first qwq-32b generation exceeded 20,000 tokens.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", type=int, default=None, help="repeat every N seconds")
    args = ap.parse_args()
    if args.watch:
        while True:
            report(args.watch)
            print(f"\n(sleeping {args.watch}s; ctrl-c to stop)\n" + "=" * 70 + "\n")
            time.sleep(args.watch)
    else:
        report(None)
