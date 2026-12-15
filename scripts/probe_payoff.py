#!/usr/bin/env python3
"""Can a small model's probe pay for itself?

The allocation ceilings (scripts/oracle_budget.py) say:
  MATH500 : allocation cannot add accuracy, but the oracle is 19.3% cheaper than the best fixed
            budget - so a probe must cost less than that 19.3% saving.
  AIME    : allocation could add up to 13.3 accuracy points, but costs the same as the best fixed
            budget - so a probe has to be paid for entirely out of an accuracy gain.

Both hinge on the probe being cheap. This computes the arithmetic from MEASURED throughput, using
each model's actual tokens/second, because "cheap" in tokens is not "cheap" in wall-clock and the
relevant budget is wall-clock when one GPU serves both models.

    python -u scripts/probe_payoff.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import models as registry  # noqa: E402

# Measured throughput (scripts/fit_models.py), tokens/second.
THROUGHPUT = {
    "r1-distill-1.5b": 213.0,
    "r1-distill-7b": 67.4,
    "r1-distill-7b-q6k": None,   # not measured
    "qwen3-4b": 101.7,
}

# From the oracle analysis. Wall-clock saving comes from the 7B tokens not spent.
CASES = [
    {
        "name": "MATH500",
        "fixed_budget": 768,
        "fixed_tok": 2243,
        "fixed_acc": 0.900,
        "oracle_tok": 1809,
        "oracle_acc": 0.900,
        "note": "allocation saves tokens, gains no accuracy",
    },
    {
        "name": "AIME 2024",
        "fixed_budget": 2048,
        "fixed_tok": 8752,
        "fixed_acc": 0.500,
        "oracle_tok": 8782,
        "oracle_acc": 0.633,
        "note": "allocation could gain accuracy, saves nothing",
    },
]


def main():
    print("=== can a probe pay for itself? ===\n")
    print("measured throughput (tokens/second, one GPU serves both models):")
    for key, value in THROUGHPUT.items():
        if value:
            print(f"  {key:<20}{value:>7.1f} tok/s")
    print()

    big_rate = THROUGHPUT["r1-distill-7b"]
    for probe_model in ("r1-distill-1.5b", "qwen3-4b"):
        probe_rate = THROUGHPUT[probe_model]
        ratio = probe_rate / big_rate
        print(f"--- probe = {probe_model} ({probe_rate:.1f} tok/s, {ratio:.1f}x the 7B) ---")
        for case in CASES:
            saved_tok = case["fixed_tok"] - case["oracle_tok"]
            # Wall-clock: the big model saves its own time; the probe costs its own.
            saved_seconds = saved_tok / big_rate
            # Break-even probe length: a probe this long costs exactly what was saved.
            break_even_tokens = saved_seconds * probe_rate
            print(f"  {case['name']:<12} fixed {case['fixed_tok']:,} -> oracle "
                  f"{case['oracle_tok']:,} tok  (saves {saved_tok:,} big-model tokens, "
                  f"{saved_seconds:.1f}s)")
            if saved_tok <= 0:
                print(f"    {'':<12} NO token saving to pay a probe with. Any probe is a net "
                      f"loss on wall-clock.")
            else:
                print(f"    {'':<12} break-even probe length: {break_even_tokens:,.0f} tokens "
                      f"at {probe_model}")
                print(f"    {'':<12} a probe of medium+30 questions averages "
                      f"~1,600 tokens, so budget:")
                feasible = break_even_tokens >= 1600
                print(f"    {'':<12} -> {'PAYABLE' if feasible else 'NOT PAYABLE'} "
                      f"({'probe fits inside the saving' if feasible else 'probe costs more than the saving'})")
            if case["oracle_acc"] > case["fixed_acc"]:
                print(f"    {'':<12} accuracy upside: "
                      f"+{(case['oracle_acc'] - case['fixed_acc']) * 100:.1f} points "
                      f"(paid out of accuracy, not tokens)")
        print()

    print("=== the constraint nobody escapes ===")
    print("  Both models share ONE GPU. A probe run while the big model is loaded either")
    print("  evicts it (reload cost: several seconds) or competes for the same VRAM. On a")
    print("  single-GPU deployment the probe is therefore not free even at 3x the speed,")
    print("  and an API-style analysis (where probe and solver have independent capacity)")
    print("  does not transfer.")
    print()
    print("  Measured reload cost on this machine is large enough to dominate: the 7B takes")
    print("  ~20-30 s to load 4.68 GB and rebuild the KV cache, against savings of a few")
    print("  seconds per query. Serving both models concurrently is not possible within")
    print("  RAM: the 7B leaves ~7 GB free and the 1.5B needs ~6.2 GB of that.")


if __name__ == "__main__":
    main()
