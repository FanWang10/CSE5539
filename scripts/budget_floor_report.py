#!/usr/bin/env python3
"""MATH500 budget floor: where does accuracy actually break?

Every budget tested earlier (1024/2048/4096/unbudgeted) scored 80%, leaving the break-even point
unknown. This reports the sweep below 1024, which is the range that matters for the question
"how far can thinking be cut before accuracy suffers".

IMPORTANT — answer-cap regime. There are two `fixed` MATH500 runs for r1-distill-7b and they used
DIFFERENT answer caps (3,000 and 40,000 characters). Their token counts are not comparable,
because a binding answer cap changes both the measured tokens and the accuracy. This script
records the cap per run and refuses to pool across regimes.

    python -u scripts/budget_floor_report.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def arms(model: str, dataset: str):
    """[(folder, answer_cap, {budget: (acc, tok, reasoning, answer, n, capped)})]"""
    out = []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") not in ("fixed", "greedy"):
            continue
        path = folder / "generations.jsonl"
        if not path.exists() or not (folder / "summary.json").exists():
            continue
        cap = (meta.get("args") or {}).get("answer_cap")
        by_budget = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            budget = r.get("budget")
            entry = by_budget.setdefault(budget, [])
            entry.append(r)
        stats = {}
        for budget, rows in by_budget.items():
            n = len(rows)
            stats[budget] = (
                sum(bool(r["correct"]) for r in rows) / n,
                statistics.mean(r.get("completion_tokens") or 0 for r in rows),
                statistics.mean(r.get("reasoning_tokens") or 0 for r in rows),
                statistics.mean(r.get("content_tokens") or 0 for r in rows),
                n,
                sum(1 for r in rows if r.get("truncated_by_answer_cap")) / n,
            )
        out.append((folder.name, cap, stats))
    return out


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "r1-distill-7b"
    print(f"=== {model} on MATH500: budget floor ===\n")

    for folder, cap, stats in arms(model, "math500"):
        if not stats:
            continue
        print(f"run {folder}   answer_cap={cap}")
        if cap in (3000, None):
            print("  NOTE: this run used a binding answer cap for some budgets, so its token")
            print("        counts and accuracy are NOT comparable to a run with a larger cap.")
        print(f"  {'budget':>8}{'n':>5}{'acc':>9}{'tok/q':>9}{'reason/q':>10}"
              f"{'answer/q':>10}{'capped':>9}")
        for budget in sorted(stats, key=lambda b: (b is None, b if b is not None else 0)):
            acc, tok, reason, answer, n, capped_rate = stats[budget]
            label = "unbudgeted" if budget in (-1, None) else str(budget)
            print(f"  {label:>8}{n:>5}{acc:>9.1%}{tok:>9,.0f}{reason:>10,.0f}"
                  f"{answer:>10,.0f}{capped_rate:>9.0%}")
        print()

    print("=== reading ===")
    print("  Compare only within a run: the answer-cap regime differs between them, and a")
    print("  binding cap both changes the accuracy and hides where the tokens went.")


if __name__ == "__main__":
    main()
