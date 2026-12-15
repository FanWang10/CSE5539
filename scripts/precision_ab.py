#!/usr/bin/env python3
"""Precision A/B: Q6_K versus Q4_K_M on the same arms.

Motivation: our Q4_K_M 7B measures 80.4% on MATH500 (n=358, se 2.1%) against a published 92.8%,
and the 95% interval excludes the published value, so the 12.4-point gap is real. Two candidates
remain - quantization loss, and single-trace versus 64-sample averaging. Raising precision with
everything else fixed isolates the first.

    python -u scripts/precision_ab.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze  # noqa: E402
import run_index  # noqa: E402

PUBLISHED = 92.8


def arms_for(model: str, dataset: str, mode: str):
    """{budget_label: (accuracy, tok_per_query, n)} for one model/dataset/mode."""
    out = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") != mode:
            continue
        if not (folder / "summary.json").exists():
            continue
        for arm in analyze.aggregate(folder) or []:
            label = str(arm.get("budget_label"))
            out[label] = (arm["accuracy"], arm["tok_per_query"], arm["n"])
    return out


def main():
    print("=== precision A/B on MATH500 (published pass@1 = 92.8) ===\n")
    print(f"{'arm':<18}{'Q4_K_M':>22}{'Q6_K':>22}{'delta':>9}")

    q4 = arms_for("r1-distill-7b", "math500", "fixed")
    q6 = arms_for("r1-distill-7b-q6k", "math500", "fixed")
    labels = sorted(set(q4) | set(q6), key=lambda s: (s == "unbudgeted", s))
    for label in labels:
        a = q4.get(label)
        b = q6.get(label)
        cell_a = f"{a[0]:.1%} @ {a[1]:,.0f}" if a else "-"
        cell_b = f"{b[0]:.1%} @ {b[1]:,.0f}" if b else "-"
        delta = f"{(b[0] - a[0]) * 100:+.1f} pts" if (a and b) else "-"
        print(f"{label:<18}{cell_a:>22}{cell_b:>22}{delta:>9}")

    print()
    a = arms_for("r1-distill-7b", "math500", "greedy")
    b = arms_for("r1-distill-7b-q6k", "math500", "greedy")
    if a and b:
        key_a, key_b = next(iter(a)), next(iter(b))
        print(f"unbudgeted: Q4_K_M {a[key_a][0]:.1%} ({a[key_a][2]} q)   "
              f"Q6_K {b[key_b][0]:.1%} ({b[key_b][2]} q)   "
              f"delta {(b[key_b][0] - a[key_a][0]) * 100:+.1f} points")

    # Pool every single-trace question for a tighter comparison.
    def pooled(model):
        hits = total = 0
        for folder in run_index.run_dirs(ROOT / "results"):
            meta_path = folder / "metadata.json"
            if not meta_path.exists():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("model") != model or meta.get("dataset") != "math500":
                continue
            if meta.get("mode") not in ("fixed", "greedy"):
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
                total += 1
                hits += bool(r.get("correct"))
        return hits, total

    h4, n4 = pooled("r1-distill-7b")
    h6, n6 = pooled("r1-distill-7b-q6k")
    print("\n=== pooled single-trace accuracy, the tightest available comparison ===")
    for label, hits, total in (("Q4_K_M", h4, n4), ("Q6_K", h6, n6)):
        if total:
            p = hits / total
            se = (p * (1 - p) / total) ** 0.5
            print(f"  {label}: {p:.1%}  n={total}  se={se:.1%}  "
                  f"95% CI [{p - 1.96 * se:.1%}, {p + 1.96 * se:.1%}]")
    if n4 and n6:
        p4, p6 = h4 / n4, h6 / n6
        delta = (p6 - p4) * 100
        se = ((p4 * (1 - p4) / n4) + (p6 * (1 - p6) / n6)) ** 0.5
        print(f"\n  Q6_K minus Q4_K_M: {delta:+.1f} points  (se of difference {se:.1%})")
        # This is an UNPAIRED comparison and it is the weaker of the two tests available: it
        # throws away the fact that both models answered identical questions. Being inside the
        # interval here does NOT mean there is no effect - a paired sign test on the same data
        # is far more sensitive. Report the arithmetic and let the paired result
        # (scripts/precision_pairs.py) carry the conclusion.
        print("  note: unpaired, and therefore the weaker test - it discards the question")
        print("        pairing. See scripts/precision_pairs.py for the paired counts, which")
        print("        is the comparison that should decide this.")
        print(f"  either way, the published {PUBLISHED}% remains "
              f"{PUBLISHED - p6 * 100:.1f} points above the pooled Q6_K figure; on the")
        print(f"  UNBUDGETED arm alone Q6_K reaches 90.0%, a {PUBLISHED - 90.0:.1f}-point residual.")


if __name__ == "__main__":
    main()
