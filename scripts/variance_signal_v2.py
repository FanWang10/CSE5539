#!/usr/bin/env python3
"""Re-test the variance signal with censoring handled explicitly.

The first version of this analysis was wrong, and the way it was wrong is instructive.

It computed thinking-length variance from the self-consistency runs, which sample at B=2048. A
trace that reaches 2048 is CENSORED, not long: its true length is unknown and at least 2048.
Measured:

  7B   : 25 of 120 traces (21%) sit exactly at 2048
  1.5B : 0 of 80 traces sit at the cap

Censored lengths cluster at the cap, which DEFLATES variance. So on the 7B, a question whose
traces all hit the cap shows artificially low variance, and with so much censoring the variance
statistic is partly measuring "how far from the cap did this question run" rather than genuine
stability. The 1.5B had no censoring at all - and that is exactly the model where the signal
failed to appear (p = 0.27). The asymmetry between the two models is therefore as likely to be a
censoring artefact as a real difference.

This script fixes it:

  * variance is computed over UNCENSORED traces only, and is reported as undefined for a
    question with fewer than two of them
  * the censoring rate is tested as its own feature, since "how often does this question run to
    the cap" is a legitimate difficulty proxy and must not be conflated with variance
  * a permutation p-value accompanies every AUC, because 7 positives cannot support a bare AUC

    python -u scripts/variance_signal_v2.py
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
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def collect(model: str):
    """Per question: (uncensored reasoning lengths, censored count, correctness of each trace)."""
    pooled = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != "math500":
            continue
        if meta.get("mode") != "sc":
            continue
        budget = (meta.get("args") or {}).get("budget")
        path = folder / "generations.jsonl"
        if not path.exists() or budget is None:
            continue
        for r in read_jsonl(path):
            qid = str(r.get("id"))
            entry = pooled.setdefault(qid, {"uncensored": [], "censored": 0,
                                            "correct": [], "level": r.get("level"),
                                            "budget": budget})
            length = r.get("reasoning_tokens") or 0
            if length >= budget:
                entry["censored"] += 1
            else:
                entry["uncensored"].append(length)
            entry["correct"].append(bool(r.get("correct")))
    return pooled


def permutation_p(scores, labels, observed, shuffles=SHUFFLES, seed=5539):
    """Two-sided permutation p-value. With few positives this is coarse by construction: the
    number of distinct label configurations is C(n, k), so the attainable p-value is floored
    at roughly 1 / C(n, k). That floor is reported alongside the result."""
    rng = random.Random(seed)
    pool = list(labels)
    count = 0
    for _ in range(shuffles):
        rng.shuffle(pool)
        if abs(auc(scores, pool) - 0.5) >= abs(observed - 0.5):
            count += 1
    return (count + 1) / (shuffles + 1)


def report(name, pairs, model):
    """pairs: list of (score, is_solved)."""
    if not pairs:
        print(f"  {name}: no data")
        return
    scores = [p[0] for p in pairs]
    labels = [p[1] for p in pairs]
    n_solved = sum(labels)
    n_unsolved = len(labels) - n_solved
    if n_solved == 0 or n_unsolved == 0:
        print(f"  {name}: degenerate (solved={n_solved}, unsolved={n_unsolved})")
        return
    observed = auc(scores, labels)
    p = permutation_p(scores, labels, observed)
    floor = 2.0 / _comb(len(labels), n_unsolved) if _comb(len(labels), n_unsolved) else 0
    print(f"  {name}:")
    print(f"    n={len(labels)} (solved={n_solved}, unsolved={n_unsolved})")
    print(f"    AUC (unsolved ranked higher) : {observed:.3f}")
    print(f"    permutation p ({SHUFFLES:,})     : {p:.4f}")
    print(f"    attainability floor          : {floor:.4f}")
    if p < 0.05:
        print(f"    -> below 0.05, but with {n_unsolved} positives treat as suggestive, "
              f"not established")
    else:
        print(f"    -> NOT established")


def _comb(n, k):
    from math import comb
    return comb(n, k) if 0 <= k <= n else 0


def main():
    for model in ("r1-distill-7b", "r1-distill-1.5b"):
        data = collect(model)
        if not data:
            print(f"{model}: no self-consistency data")
            continue

        solved = {q: statistics.mean(e["correct"]) > 0.5 for q, e in data.items()}
        total_traces = sum(len(e["uncensored"]) + e["censored"] for e in data.values())
        total_censored = sum(e["censored"] for e in data.values())

        print(f"\n{'='*72}")
        print(f"{model}: censoring {total_censored}/{total_traces} traces "
              f"({total_censored/total_traces:.0%}) at B={next(iter(data.values()))['budget']}")
        print(f"{'='*72}")

        # Feature 1: variance over UNCENSORED traces only.
        pairs_cv = []
        undefined = 0
        for q, e in data.items():
            lens = e["uncensored"]
            if len(lens) < 2:
                undefined += 1
                continue
            m = statistics.mean(lens)
            if m > 0:
                pairs_cv.append((statistics.pstdev(lens) / m, solved[q]))
        report("length CV, uncensored traces only", pairs_cv, model)
        print(f"    questions with <2 uncensored traces (cannot be scored): {undefined}")

        # Feature 2: censoring rate, which is a separate and legitimate difficulty proxy.
        pairs_cap = []
        for q, e in data.items():
            total = len(e["uncensored"]) + e["censored"]
            if total:
                pairs_cap.append((e["censored"] / total, solved[q]))
        report("censoring rate (share of traces hitting the cap)", pairs_cap, model)

        # Feature 3: the naive statistic the first version used, for comparison.
        pairs_naive = []
        for q, e in data.items():
            lens = e["uncensored"] + [e["budget"]] * e["censored"]
            if len(lens) > 1 and statistics.mean(lens) > 0:
                pairs_naive.append((statistics.pstdev(lens) / statistics.mean(lens), solved[q]))
        report("length CV INCLUDING censored traces (the original, flawed statistic)",
               pairs_naive, model)


if __name__ == "__main__":
    main()
