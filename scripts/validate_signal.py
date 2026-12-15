#!/usr/bin/env python3
"""Does the difficulty signal actually predict whether a question is answerable?

The proposed method rests on one assumption: a cheap probe rollout carries enough
information to allocate budget better than a fixed budget does. If probe features do
not separate solvable from unsolvable questions, the allocator is guessing and the
whole macro layer is dead weight.

This measures that directly from probe records, using AUC (the probability that a
solvable question is ranked above an unsolvable one by the feature). AUC 0.5 means the
feature is noise.

    python -u scripts/validate_signal.py
    python -u scripts/validate_signal.py --folder results/<run>
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def auc(scores: list, labels: list) -> float:
    """Rank-based AUC with ties handled by averaging."""
    pairs = sorted(zip(scores, labels), key=lambda p: p[0])
    # Rank positions, averaging over ties.
    ranks = [0.0] * len(pairs)
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        average_rank = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = average_rank
        i = j + 1
    positives = [r for r, (_, label) in zip(ranks, pairs) if label]
    n_pos, n_neg = len(positives), len(pairs) - len(positives)
    if not n_pos or not n_neg:
        return float("nan")
    return (sum(positives) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def collect_probes(folder: Path):
    path = folder / "generations.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r.get("phase") == "probe" and not r.get("error")]


def report(folder: Path):
    probes = collect_probes(folder)
    if len(probes) < 4:
        return None
    # "Solvable" from the adaptive arm's final outcome, not the probe's own correctness,
    # so the feature is evaluated against the thing we actually want to predict.
    chosen = {}
    path = folder / "generations.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("phase") == "adaptive_choice":
            chosen[str(row["id"])] = row

    usable = [p for p in probes if str(p["id"]) in chosen]
    if len(usable) < 4:
        return None

    labels = [bool(chosen[str(p["id"])]["correct"]) for p in usable]
    lengths = [p.get("reasoning_tokens") or 0 for p in usable]
    confidences = [-(p.get("mean_logprob") if p.get("mean_logprob") is not None else -2.0)
                   for p in usable]  # negate: lower logprob = harder

    return {
        "folder": folder.name,
        "n": len(usable),
        "accuracy": statistics.mean(labels),
        "auc_length": auc(lengths, labels),
        "auc_neg_logprob": auc(confidences, labels),
        "mean_len_solved": statistics.mean([l for l, y in zip(lengths, labels) if y]) if any(labels) else float("nan"),
        "mean_len_unsolved": statistics.mean([l for l, y in zip(lengths, labels) if not y]) if not all(labels) else float("nan"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, help="a single run directory")
    parser.add_argument("--min-n", type=int, default=8)
    args = parser.parse_args()

    if args.folder:
        folders = [args.folder]
    else:
        # run_index excludes rejected measurements and archived smoke runs, so a plausible but
        # invalid arm cannot inflate the sample these statistics are computed on.
        folders = [f for f in run_index.run_dirs(ROOT / "results") if "adaptive" in f.name]

    found = False
    for folder in folders:
        result = report(folder)
        if not result or result["n"] < args.min_n:
            continue
        found = True
        print(f"\n=== {result['folder']}  (n={result['n']}, accuracy={result['accuracy']:.0%}) ===")
        print(f"  AUC of probe thinking length              : {result['auc_length']:.3f}")
        print(f"  AUC of probe mean log-prob (negated)      : {result['auc_neg_logprob']:.3f}")
        print(f"  mean probe length when finally solved     : {result['mean_len_solved']:.0f}")
        print(f"  mean probe length when finally unsolved   : {result['mean_len_unsolved']:.0f}")
        print("  (AUC 0.5 = no signal; >0.5 means the feature ranks harder questions higher)")

    if not found:
        print(f"no adaptive runs with at least {args.min_n} probes and outcomes yet")
        print("run: python -u scripts/run_experiment.py --mode adaptive ...")


if __name__ == "__main__":
    main()
