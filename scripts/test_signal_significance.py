#!/usr/bin/env python3
"""Is the difficulty signal statistically distinguishable from chance?

An AUC of 0.238 looks dramatic, but it was measured on 20 questions with only a handful
of unsolved ones. With that few positives, an AUC far from 0.5 is easy to obtain by
accident. The calibration step then chose a feature direction based on that number, and
the chosen direction allocates the LARGEST budget to short, confident probes -- which is
semantically backwards and is a warning sign.

This runs a permutation test: shuffle the outcome labels many times, recompute the AUC, and
report how often a value at least as extreme appears by chance. If the empirical AUC is
inside the bulk of the null distribution, the signal is not established and the calibration
should not be trusted.

    python -u scripts/test_signal_significance.py
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_signal import auc  # noqa: E402
import run_index  # noqa: E402

PERMUTATIONS = 20000


def collect(folders):
    pairs = []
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
        probes = {str(r["id"]): r for r in rows if r.get("phase") == "probe" and not r.get("error")}
        choices = {str(r["id"]): r for r in rows if r.get("phase") == "adaptive_choice"}
        for key, probe in probes.items():
            choice = choices.get(key)
            if not choice:
                continue
            pairs.append({
                "run": folder.name,
                "length": probe.get("reasoning_tokens") or 0,
                "logprob": probe.get("mean_logprob"),
                "correct": bool(choice.get("correct")),
            })
    return pairs


def permutation_p(feature: list, labels: list, observed: float) -> float:
    """Two-sided permutation p-value for a rank statistic."""
    rng = random.Random(20240930)
    shuffled = list(labels)
    extreme = 0
    for _ in range(PERMUTATIONS):
        rng.shuffle(shuffled)
        value = auc(feature, shuffled)
        if abs(value - 0.5) >= abs(observed - 0.5) - 1e-12:
            extreme += 1
    return (extreme + 1) / (PERMUTATIONS + 1)


def report(pairs, label):
    labels = [p["correct"] for p in pairs]
    positives = sum(labels)
    print(f"\n=== {label} ===")
    print(f"  pairs={len(pairs)}  solved={positives}  unsolved={len(pairs) - positives}")
    if positives in (0, len(pairs)):
        print("  no variation in outcomes; AUC undefined")
        return None

    results = {}
    for name, feature in (("thinking length", [p["length"] for p in pairs]),
                          ("negated mean log-prob",
                           [-(p["logprob"] if p["logprob"] is not None else -2.0) for p in pairs])):
        observed = auc(feature, labels)
        p_value = permutation_p(feature, labels, observed)
        verdict = "NOT established" if p_value > 0.05 else "significant at 0.05"
        print(f"  {name:<24} AUC={observed:.3f}  permutation p={p_value:.4f}  -> {verdict}")
        results[name] = {"auc": observed, "p": p_value}

    solved = [p["length"] for p in pairs if p["correct"]]
    unsolved = [p["length"] for p in pairs if not p["correct"]]
    if solved and unsolved:
        print(f"  probe length: solved mean={statistics.mean(solved):.0f} (n={len(solved)})  "
              f"unsolved mean={statistics.mean(unsolved):.0f} (n={len(unsolved)})")
        gap = statistics.mean(unsolved) - statistics.mean(solved)
        print(f"  difference of means = {gap:+.0f} tokens")
        print("  A gap this small relative to per-item spread carries little information;")
        print("  check the permutation p-value above before relying on the direction.")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-archive", action="store_true")
    args = parser.parse_args()

    folders = [f for f in run_index.run_dirs(ROOT / "results") if "adaptive" in f.name]
    if args.include_archive:
        folders += [f for f in run_index.run_dirs(ROOT / "results", include_archive=True)
            if "adaptive" in f.name and "_archive" in f.parts]

    pairs = collect(folders)
    if not pairs:
        print("no adaptive runs with probe and outcome records yet")
        return

    # Pooled across runs, then per run, so a signal in one model is not hidden by another.
    by_run = {}
    for pair in pairs:
        by_run.setdefault(pair["run"], []).append(pair)

    summary = {"pooled": report(pairs, "pooled over all adaptive runs")}
    for run, subset in sorted(by_run.items()):
        if len(subset) >= 8:
            summary[run] = report(subset, run)

    out = ROOT / "results" / "signal_significance.json"
    out.write_text(json.dumps({"permutations": PERMUTATIONS, "results": summary}, indent=2) + "\n")
    print(f"\nwrote {out}")
    print("\nInterpretation: if the permutation p-value exceeds 0.05, the feature direction is")
    print("NOT established and scripts/calibrate.py should not be trusted to set its sign.")


if __name__ == "__main__":
    main()
