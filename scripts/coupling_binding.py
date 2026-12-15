#!/usr/bin/env python3
"""Does the shared output budget actually BIND in our runs?

The Coupling Tax is about a shared output-token budget: reasoning and answer compete for one
limit, and long traces crowd out the answer. If that limit is never approached, the tax cannot be
operating and a "split budget" intervention has nothing to decouple.

This checks, from recorded generations, how close each arm came to its context ceiling. It is the
precondition test for running a split-budget arm at all - worth doing before spending hours on one.

    python -u scripts/coupling_binding.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402
import models as registry  # noqa: E402


def main():
    print("=== is the shared output budget binding? ===\n")
    for model, dataset in (("r1-distill-7b", "math500"),
                           ("r1-distill-7b", "aime2024")):
        spec = registry.spec(model)
        ceiling = spec["ctx"]
        rows = []
        for folder in run_index.run_dirs(ROOT / "results"):
            meta_path = folder / "metadata.json"
            if not meta_path.exists():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("model") != model or meta.get("dataset") != dataset:
                continue
            if not (folder / "summary.json").exists():
                continue
            for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("phase") in ("probe", "adaptive"):
                    continue
                r["_mode"] = meta.get("mode")
                rows.append(r)
        if not rows:
            continue

        print(f"--- {model} on {dataset}: context ceiling {ceiling:,} tokens ---")
        print(f"  {'arm':>10}{'n':>5}{'mean total':>12}{'p95 total':>11}"
              f"{'% of ceiling':>14}{'hit ceiling':>13}")
        by_arm = {}
        for r in rows:
            budget = r.get("budget")
            label = "unbudgeted" if budget in (-1, None) else f"B={budget}"
            by_arm.setdefault(label, []).append(r)
        for label in sorted(by_arm, key=lambda k: (k != "unbudgeted", k)):
            group = by_arm[label]
            totals = sorted(r.get("completion_tokens") or 0 for r in group)
            mean = statistics.mean(totals)
            p95 = totals[int(len(totals) * 0.95) - 1] if len(totals) > 1 else totals[0]
            hit = sum(1 for t in totals if t >= ceiling * 0.98)
            print(f"  {label:>10}{len(group):>5}{mean:>12,.0f}{p95:>11,.0f}"
                  f"{mean / ceiling:>13.0%}{f'{hit}/{len(group)}':>13}")
        print()

    print("=== reading ===")
    print("  If mean total is far below the ceiling and almost nothing hits it, the shared budget is")
    print("  NOT binding, and a split-budget intervention has nothing to decouple: the answer is not")
    print("  being crowded out by the trace, because neither is near the limit.")
    print()
    print("  That distinction matters for what our relocation measurement means. We observe the")
    print("  answer channel GROWING as the thinking budget tightens - but that is caused by the")
    print("  budget forcing the model to close </think> early, not by the answer competing for space.")
    print("  It is the same visible symptom from a different cause, and the Coupling Tax names the")
    print("  competition, not the forcing.")


if __name__ == "__main__":
    main()
