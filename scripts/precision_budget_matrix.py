#!/usr/bin/env python3
"""Precision x budget matrix: how quantization interacts with the thinking budget.

Motivation. The Q6_K floor run showed 90.0% at a 128-token thinking budget, while Q4_K_M needed a
768-token budget to reach the same 90.0%. If that holds up, precision and budget are not
independent: a more precise model may extract the same accuracy from far fewer thinking tokens,
which would matter more than the 3-10 point accuracy difference on its own.

This prints the full grid from whatever runs are recorded, plus the per-cell token cost, because a
precision argument that ignores cost is not usable.

CAVEAT this script prints and does not paper over: each cell is n=30 and these are DIFFERENT
question samples across some seeds, so the cells are not paired and a 3-7 point per-cell difference
is not statistically resolvable. Run scripts/power_check.py for the interval arithmetic.

    python -u scripts/precision_budget_matrix.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

MODELS = {"Q4_K_M": "r1-distill-7b", "Q6_K": "r1-distill-7b-q6k"}
ORDER = [128, 256, 384, 512, 768, 1024, 2048, 4096, "unbudgeted"]


def collect(model: str, dataset: str):
    cells = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") not in ("fixed", "greedy"):
            continue
        if not (folder / "summary.json").exists():
            continue
        cap = (meta.get("args") or {}).get("answer_cap")
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            budget = r.get("budget")
            key = "unbudgeted" if budget in (-1, None) else budget
            cells.setdefault(key, []).append((r, cap))
    return cells


def main():
    dataset = sys.argv[1] if len(sys.argv) > 1 else "math500"
    grids = {label: collect(model, dataset) for label, model in MODELS.items()}
    if not any(grids.values()):
        print(f"no records for {dataset}")
        return

    print(f"=== {dataset}: thinking budget x weight precision ===")
    print("each cell: accuracy @ mean tokens/query;  n per cell shown once per row\n")
    header = f"{'budget':>11}"
    for label in MODELS:
        header += f"{label:>21}"
    header += f"{'delta':>10}"
    print(header)

    for budget in ORDER:
        line = f"{str(budget):>11}"
        values = {}
        for label in MODELS:
            group = grids[label].get(budget)
            if not group:
                line += f"{'-':>21}"
                continue
            rows = [r for r, _ in group]
            acc = sum(bool(r["correct"]) for r in rows) / len(rows)
            tok = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
            caps = {c for _, c in group}
            flag = "*" if caps != {40000} else ""
            values[label] = acc
            line += f"{acc:>12.1%} @{tok:>6,.0f}{flag}"
        if len(values) == 2:
            line += f"{(values['Q6_K'] - values['Q4_K_M']) * 100:>+9.1f}p"
        print(line)

    print("\n  * marks a cell whose answer cap differed from 40000, so its tokens are not")
    print("    comparable to the others (see docs/findings/answer_relocation.md).")

    # Where does each precision first reach the other's best accuracy?
    print("\n=== the budget each precision needs for a given accuracy ===")
    for label in MODELS:
        grid = grids[label]
        points = []
        for budget in ORDER:
            group = grid.get(budget)
            if not group:
                continue
            rows = [r for r, _ in group]
            acc = sum(bool(r["correct"]) for r in rows) / len(rows)
            tok = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
            points.append((budget, acc, tok))
        if not points:
            continue
        best = max(a for _, a, _ in points)
        # Cheapest budget within 0 points of this model's own best (exact match, since n is small).
        matching = [(b, a, t) for b, a, t in points if abs(a - best) < 1e-9]
        cheapest = min(matching, key=lambda x: x[2])
        print(f"  {label}: best {best:.1%}; cheapest budget reaching it: "
              f"B={cheapest[0]} at {cheapest[2]:,.0f} tok/query")

    print("\n  CAVEAT: cells are n=30 and some use different question seeds, so they are not")
    print("  paired. A 3-7 point per-cell difference is not resolvable at this n. Treat the")
    print("  gradient as a hypothesis for the n=120 sweep, not as a finding.")


if __name__ == "__main__":
    main()
