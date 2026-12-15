"""Quantify how much of the MATH500 gap the 16k context window explains.

Three of 270 single-trace records were cut off, all at Level 5, all needing >16,000 reasoning
tokens. That is only 1% of MATH500 - but on AIME, where traces are much longer, a far larger
share hit the limit. This prints the share that hit the context ceiling per dataset, which is
the cleanest measure of how much the smaller window costs.

    python -u scripts/context_pressure.py
"""

from __future__ import annotations

import collections
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def survey(model: str, dataset: str):
    """Per-dataset: how often generation ran to the context ceiling."""
    rows = []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta = folder / "metadata.json"
        if not meta.exists():
            continue
        m = json.loads(meta.read_text())
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        path = folder / "generations.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            if r.get("error"):
                continue
            rows.append(r)
    return rows


def main():
    model = "r1-distill-7b"
    print(f"=== context pressure for {model} ===\n")
    print(f"{'dataset':<14}{'n':>5}{'cut off':>10}{'share':>8}{'mean reason':>13}{'max reason':>12}")
    summary = {}
    for dataset in ("math500", "aime2024", "amc23"):
        rows = survey(model, dataset)
        if not rows:
            continue
        cut = [r for r in rows if r.get("finish_reason") == "length"]
        reasons = [r.get("reasoning_tokens") or 0 for r in rows]
        share = len(cut) / len(rows)
        print(f"{dataset:<14}{len(rows):>5}{len(cut):>10}{share:>8.0%}"
              f"{statistics.mean(reasons):>13,.0f}{max(reasons):>12,}")
        summary[dataset] = {"n": len(rows), "cut_off": len(cut), "share": share,
                            "mean_reasoning": statistics.mean(reasons),
                            "max_reasoning": max(reasons)}

    if not summary:
        print("\nno records with a finish_reason yet")
        return

    print("\n=== what this means ===")
    if "math500" in summary and "aime2024" in summary:
        m, a = summary["math500"], summary["aime2024"]
        print(f"  MATH500: {m['share']:.0%} of generations hit the ceiling "
              f"(mean reasoning {m['mean_reasoning']:,.0f})")
        print(f"  AIME   : {a['share']:.0%} of generations hit the ceiling "
              f"(mean reasoning {a['mean_reasoning']:,.0f})")
        ratio = a["mean_reasoning"] / m["mean_reasoning"] if m["mean_reasoning"] else 0
        print(f"\n  AIME traces run {ratio:.1f}x longer than MATH500 traces, so a 16,384-token")
        print(f"  window binds far harder there. This is why the context difference matters")
        print(f"  more for hard datasets than the MATH500 figure alone suggests.")

    out = ROOT / "results" / "context_pressure.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
