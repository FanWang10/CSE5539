#!/usr/bin/env python3
"""Audit grading: how many incorrect answers are probably right but written differently?

The grader uses exact match plus rational equivalence, deliberately not a symbolic
equivalence engine. That understates accuracy on hard problems, and it biases against
whichever arm solves more of them — so the size of the gap matters for the write-up.

This does not fix grading. It measures the headroom by looking at incorrect predictions
and classifying why they failed, so the paper can state a bounded claim instead of
guessing. Cases where the model was simply wrong are separated from cases that look like
a representational mismatch.

    python -u scripts/audit_grading.py
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from grading import normalize, rational  # noqa: E402
import run_index  # noqa: E402

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def to_float(text: str):
    try:
        return float(str(text).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def classify(prediction, gold) -> str:
    """Best-effort reason an incorrect answer failed, without a CAS."""
    if prediction is None:
        return "no_answer_extracted"

    left, right = normalize(prediction), normalize(gold)
    if left == right:
        return "would_have_matched"          # should not happen; grader would accept

    # Pure rational comparison, including different but equivalent fractional forms.
    try:
        a, b = rational(left), rational(right)
        if a is not None and b is not None and a == b:
            return "rational_equivalent"
    except (ValueError, ZeroDivisionError):
        pass

    # Numeric comparison, e.g. 0.5 vs 1/2 already covered, but 6 vs 6.0 or -0 vs 0.
    fa, fb = to_float(left), to_float(right)
    if fa is not None and fb is not None and abs(fa - fb) <= 1e-6 * max(1.0, abs(fa), abs(fb)):
        return "numeric_equivalent"

    # Same multiset of numbers but different arrangement: often an ordering or sign
    # formatting difference rather than a genuinely different answer.
    na = sorted(NUMBER.findall(left))
    nb = sorted(NUMBER.findall(right))
    if na and na == nb:
        return "same_numbers_different_form"

    # One is a superset/truncation of the other: e.g. unreduced vs reduced fraction text.
    if left and right and (left in right or right in left):
        return "substring_relation"

    # LaTeX command differences only, e.g. \\dfrac vs \\frac already normalized.
    stripped_left = re.sub(r"\\[a-zA-Z]+", "", left)
    stripped_right = re.sub(r"\\[a-zA-Z]+", "", right)
    if stripped_left and stripped_left == stripped_right:
        return "latex_command_difference"

    return "genuinely_different"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-archive", action="store_true")
    args = parser.parse_args()

    # Rejected measurements must not contribute to a grading audit either. run_index is the
    # single place that decides validity, so the rule cannot drift between scripts.
    folders = run_index.run_dirs(ROOT / "results", include_archive=args.include_archive)

    overall = collections.Counter()
    per_run = []

    for folder in folders:
        path = folder / "generations.jsonl"
        if not path.exists():
            continue
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        counts = collections.Counter()
        for row in rows:
            # Only question-level outcomes; skip probe and individual traces.
            if row.get("phase") == "probe":
                continue
            if row.get("phase") not in (None, "adaptive_choice") and "consensus_answer" not in row:
                continue
            if row.get("phase") is None and "consensus_answer" not in row and not row.get("correct"):
                pass
            if row.get("correct"):
                continue
            counts[classify(row.get("prediction"), row.get("gold"))] += 1

        if counts:
            per_run.append((folder.name, counts))
            overall.update(counts)

    print("=== why incorrect answers failed ===\n")
    for name, counts in per_run:
        total = sum(counts.values())
        if not total:
            continue
        print(f"{name}")
        for reason, n in counts.most_common():
            print(f"    {reason:<28} {n:>4}  ({n/total:>5.1%})")
        print()

    total = sum(overall.values())
    if not total:
        print("no incorrect answers found")
        return

    print(f"=== pooled over {total} incorrect answers ===")
    for reason, n in overall.most_common():
        print(f"  {reason:<28} {n:>5}  ({n/total:>5.1%})")

    recoverable = sum(overall[r] for r in
                      ("would_have_matched", "rational_equivalent", "numeric_equivalent",
                       "latex_command_difference"))
    optimistic = recoverable + overall["same_numbers_different_form"]
    print(f"\n  confidently recoverable by better grading : {recoverable} "
          f"({recoverable/total:.1%} of failures)")
    print(f"  upper bound if same-number cases count too: {optimistic} "
          f"({optimistic/total:.1%} of failures)")
    print(f"  genuinely different (model was wrong)     : {overall['genuinely_different']} "
          f"({overall['genuinely_different']/total:.1%})")
    print("\nThis bounds the grading limitation; it does not correct it. Any figure quoted "
          "in the paper should be the conservative one.")


if __name__ == "__main__":
    main()
