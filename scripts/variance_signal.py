#!/usr/bin/env python3
"""Test a difficulty signal that needs no correctness labels.

Correctness is a binary outcome on a benchmark the model mostly gets right, which is a poor
calibration target and the reason the permutation test found nothing. A better target may be
available without labels at all:

  thinking-length variance across repeated samples of the SAME question.

A question whose reasoning trajectory is unstable across samples is one sitting at the model's
capability boundary - exactly where extra compute could matter. This is continuous rather than
binary, so it does not need many unsolved questions to be measurable.

The self-consistency runs already hold four independent traces per question, so this costs
nothing to evaluate. AUC is reported with a permutation p-value, because an AUC from a handful
of positives is otherwise arbitrary.

    python -u scripts/variance_signal.py
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402
from validate_signal import auc  # noqa: E402

SHUFFLES = 20000


def read_jsonl(path: Path):
    # Explicit UTF-8: the traces contain LaTeX and non-ASCII, and the platform default
    # codepage cannot decode them.
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def collect(model: str, dataset: str):
    """Per question: reasoning lengths of every independent trace, and whether it was solved."""
    per_question = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") != "sc":
            continue
        path = folder / "generations.jsonl"
        if not path.exists():
            continue
        for r in read_jsonl(path):
            qid = str(r.get("id"))
            entry = per_question.setdefault(qid, {"lengths": [], "correct": [],
                                                  "level": r.get("level")})
            entry["lengths"].append(r.get("reasoning_tokens") or 0)
            entry["correct"].append(bool(r.get("correct")))
    return per_question


def permutation_p(scores, labels, observed, shuffles=SHUFFLES, seed=5539):
    rng = random.Random(seed)
    pool = list(labels)
    count = 0
    for _ in range(shuffles):
        rng.shuffle(pool)
        if abs(auc(scores, pool) - 0.5) >= abs(observed - 0.5):
            count += 1
    return (count + 1) / (shuffles + 1)


def main():
    for model in ("r1-distill-7b", "r1-distill-1.5b"):
        data = collect(model, "math500")
        if not data:
            print(f"{model}: no self-consistency runs with multiple traces")
            continue

        multi = {q: e for q, e in data.items() if len(e["lengths"]) > 1}
        print(f"\n=== {model}: thinking-length variance as a label-free signal ===")
        print(f"  questions with multiple traces: {len(multi)}")

        # Question is "solved" when the majority vote is right.
        solved = {q: statistics.mean(e["correct"]) > 0.5 for q, e in multi.items()}
        n_solved = sum(solved.values())
        n_unsolved = len(solved) - n_solved
        print(f"  solved by majority vote: {n_solved}   unsolved: {n_unsolved}")
        if n_unsolved == 0 or n_solved == 0:
            print("  -> degenerate: need both classes present to compute an AUC")
            continue

        # Feature 1: coefficient of variation of reasoning length across traces.
        cv, label = [], []
        spread, label_spread = [], []
        for q, e in sorted(multi.items()):
            lengths = e["lengths"]
            m = statistics.mean(lengths)
            if m <= 0:
                continue
            cv.append(statistics.pstdev(lengths) / m)
            spread.append(max(lengths) - min(lengths))
            label.append(solved[q])
            label_spread.append(solved[q])

        for name, scores in (("length CV", cv), ("length spread", spread)):
            observed = auc(scores, label)
            p = permutation_p(scores, label, observed)
            direction = "harder questions vary MORE" if observed > 0.5 else \
                        "harder questions vary LESS"
            print(f"\n  {name}:")
            print(f"    AUC (unsolved ranked higher) : {observed:.3f}")
            print(f"    permutation p ({SHUFFLES:,})     : {p:.3f}")
            print(f"    direction                    : {direction}")
            if p < 0.05:
                print(f"    -> SIGNAL ESTABLISHED (p < 0.05)")
            else:
                print(f"    -> NOT established: p >= 0.05, treat as noise")

        # Also check whether variance correlates with level, which needs no outcomes at all.
        by_level = {}
        for q, e in multi.items():
            lengths = e["lengths"]
            m = statistics.mean(lengths)
            if m > 0 and e["level"] is not None:
                by_level.setdefault(e["level"], []).append(statistics.pstdev(lengths) / m)
        if by_level:
            print(f"\n  mean length-CV by difficulty level (label-free):")
            for level in sorted(by_level):
                print(f"    L{level}: {statistics.mean(by_level[level]):.3f}  "
                      f"(n={len(by_level[level])})")


if __name__ == "__main__":
    main()
