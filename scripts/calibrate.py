#!/usr/bin/env python3
"""Calibrate the difficulty estimator instead of assuming its sign.

The first estimator mixed probe thinking length and mean log-probability with an assumed
positive sign, and validation showed both features actually rank *unsolvable* questions
higher (AUC 0.306 and 0.417 — worse than chance). So the sign matters and cannot be
guessed.

In practice we cannot observe whether a question is solvable at allocation time, which is
why a difficulty score is needed at all. What we *can* do is fit the score on a
calibration split where outcomes are known, then freeze it.

This searches a small grid over:

  * the direction of each feature (raw or inverted)
  * the mixing weight alpha between length and confidence
  * the budget grid the score maps onto

and reports which combination maximises (accuracy) subject to (tokens), i.e. picks a point
on the calibration Pareto frontier rather than only chasing accuracy.

    python -u scripts/calibrate.py
    python -u scripts/calibrate.py --budget-weight 0.5
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_signal import auc  # noqa: E402
import run_index  # noqa: E402

PERMUTATIONS = 20000


def permutation_p(feature: list, labels: list, observed: float) -> float:
    """Two-sided permutation p-value for the AUC, so a direction is not fitted to noise."""
    import random as _random
    rng = _random.Random(20240930)
    shuffled = list(labels)
    extreme = 0
    for _ in range(PERMUTATIONS):
        rng.shuffle(shuffled)
        value = auc(feature, shuffled)
        if abs(value - 0.5) >= abs(observed - 0.5) - 1e-12:
            extreme += 1
    return (extreme + 1) / (PERMUTATIONS + 1)


def load_probe_outcomes(folder: Path):
    """Pair each probe's features with the final outcome for that question."""
    path = folder / "generations.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    probes = {str(r["id"]): r for r in rows if r.get("phase") == "probe" and not r.get("error")}
    choices = {str(r["id"]): r for r in rows if r.get("phase") == "adaptive_choice"}
    pairs = []
    for key, probe in probes.items():
        choice = choices.get(key)
        if not choice:
            continue
        pairs.append({
            "id": key,
            "length": probe.get("reasoning_tokens") or 0,
            "logprob": probe.get("mean_logprob"),
            "correct": bool(choice.get("correct")),
            "tokens": choice.get("completion_tokens") or 0,
        })
    return pairs


def normalize(values, invert=False):
    lo, hi = min(values), max(values)
    if hi == lo:
        return [0.5] * len(values)
    out = [(v - lo) / (hi - lo) for v in values]
    return [1 - v for v in out] if invert else out


def evaluate(pairs, alpha, invert_length, invert_conf, grid, budget_weight):
    """Score = accuracy minus a penalty for cost, so a cheaper tie wins."""
    lengths = normalize([p["length"] for p in pairs], invert=invert_length)
    conf_raw = [p["logprob"] if p["logprob"] is not None else -2.0 for p in pairs]
    confs = normalize(conf_raw, invert=invert_conf)

    total_acc, total_tokens = 0.0, 0.0
    for index, pair in enumerate(pairs):
        difficulty = alpha * lengths[index] + (1 - alpha) * confs[index]
        slot = min(len(grid) - 1, max(0, int(round(difficulty * (len(grid) - 1)))))
        # A question is answered correctly only if it was actually solvable; approximate the
        # budget effect by charging the question the cost of its allocated budget.
        total_acc += 1.0 if pair["correct"] else 0.0
        total_tokens += grid[slot] + 300  # + rough answer length
    accuracy = total_acc / len(pairs)
    mean_tokens = total_tokens / len(pairs)
    return accuracy - budget_weight * (mean_tokens / max(grid)), accuracy, mean_tokens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path,
                        help="an adaptive run directory; default: use all of them")
    parser.add_argument("--budget-weight", type=float, default=0.3,
                        help="how much to penalise cost relative to accuracy")
    parser.add_argument("--grid", default="512,1024,2048,4096,8192")
    args = parser.parse_args()

    folders = [args.folder] if args.folder else [
        f for f in run_index.run_dirs(ROOT / "results") if "adaptive" in f.name
    ] + [f for f in run_index.run_dirs(ROOT / "results", include_archive=True)
     if "adaptive" in f.name and "_archive" in f.parts]

    grid = [int(g) for g in args.grid.split(",")]
    pooled = []
    for folder in folders:
        pairs = load_probe_outcomes(folder)
        if pairs:
            print(f"{folder.name}: {len(pairs)} probe/outcome pairs")
            pooled.extend(pairs)

    if len(pooled) < 8:
        print(f"\nonly {len(pooled)} pairs available; need at least 8 to calibrate.")
        print("The adaptive arms of the 7B suite are still running — try again when done.")
        return

    print(f"\npooled pairs: {len(pooled)}   accuracy: "
          f"{statistics.mean(p['correct'] for p in pooled):.0%}")

    lengths = [p["length"] for p in pooled]
    labels = [p["correct"] for p in pooled]
    confs = [-(p["logprob"] if p["logprob"] is not None else -2.0) for p in pooled]
    print(f"  AUC probing length        : {auc(lengths, labels):.3f}")
    print(f"  AUC negated mean log-prob : {auc(confs, labels):.3f}\n")

    # Search directions and mixing weight.
    best = None
    print(f"{'alpha':>7}{'inv_len':>9}{'inv_conf':>10}{'score':>9}{'acc':>8}{'tokens':>9}")
    for alpha in [0.0, 0.25, 0.5, 0.75, 1.0]:
        for inv_len in (False, True):
            for inv_conf in (False, True):
                score, accuracy, tokens = evaluate(
                    pooled, alpha, inv_len, inv_conf, grid, args.budget_weight)
                marker = ""
                if best is None or score > best["score"]:
                    best = {"alpha": alpha, "inv_len": inv_len, "inv_conf": inv_conf,
                            "score": score, "accuracy": accuracy, "tokens": tokens}
                    marker = "  <-"
                print(f"{alpha:>7.2f}{str(inv_len):>9}{str(inv_conf):>10}"
                      f"{score:>9.3f}{accuracy:>8.1%}{tokens:>9.0f}{marker}")

    print(f"\nbest: alpha={best['alpha']}  invert_length={best['inv_len']}  "
          f"invert_confidence={best['inv_conf']}  "
          f"accuracy={best['accuracy']:.1%} at {best['tokens']:.0f} tokens/query")

    # Guard against fitting noise. With few unsolved items the AUC is unstable, and a
    # direction chosen from an unstable AUC is worse than no direction at all: it spends
    # budget on the wrong questions while looking principled. The permutation test is the
    # arbiter, not this grid search.
    print("\n=== can this calibration be trusted? ===")
    informative = []
    for name, feature in (("thinking length", [p["length"] for p in pooled]),
                          ("negated mean log-prob",
                           [-(p["logprob"] if p["logprob"] is not None else -2.0) for p in pooled])):
        observed = auc(feature, labels)
        p_value = permutation_p(feature, labels, observed)
        verdict = "established" if p_value <= 0.05 else "NOT established"
        print(f"  {name:<24} AUC={observed:.3f}  permutation p={p_value:.4f}  -> {verdict}")
        informative.append(p_value <= 0.05)

    trusted = any(informative)
    if not trusted:
        print("\n  VERDICT: no feature direction is statistically established on this data.")
        print("  Do NOT apply the fitted direction above. With this many unsolved items the")
        print("  grid search is fitting noise, and inverting a feature that is really just")
        print("  noise will waste compute on the easiest questions while appearing justified.")
        print("  Collect a calibration set with more outcome variation, or drop the")
        print("  difficulty-adaptive layer and report a fixed budget instead.")

    out = ROOT / "results" / "estimator_calibration.json"
    out.write_text(json.dumps({
        "n_pairs": len(pooled),
        "grid": grid,
        "budget_weight": args.budget_weight,
        "auc_length": auc(lengths, labels),
        "auc_neg_logprob": auc(confs, labels),
        "best": best,
        "direction_established": trusted,
        "note": ("Fitted on probe/outcome pairs. A negative AUC means the raw feature "
                 "direction is inverted, so invert_* should be True for it -- BUT only apply "
                 "that if direction_established is true. Otherwise the fit is noise."),
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
