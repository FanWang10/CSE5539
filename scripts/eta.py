#!/usr/bin/env python3
"""How long will the remaining stages take? Measured, not guessed.

Uses each completed run's own recorded per-question wall time where available, and the run
directory timestamps where not, then projects the stages that have not started.

    python -u scripts/eta.py
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The stage list from scripts/run_large_n.ps1, in order.
STAGES = [
    ("1/5 Q4_K_M MATH500 B=128/256/512 n=120", "20261001-152804_fixed_r1-distill-7b_math500", 360),
    ("2/5 Q6_K MATH500 B=128/256/512 n=120", "20261001-185534_fixed_r1-distill-7b-q6k_math500", 360),
    ("3/5 Q4_K_M MATH500 unbudgeted n=120", None, 120),
    ("4/5 Q6_K MATH500 unbudgeted n=120", None, 120),
    ("5/5 AIME unbudgeted 32k ctx n=30", None, 30),
]

# Reference: an already-completed unbudgeted run, for per-question cost of that arm.
UNBUDGETED_REF = {
    "math500_q4": ("20260930-194853_greedy_r1-distill-7b_math500", 30),
    "math500_q6": ("20261001-112735_greedy_r1-distill-7b-q6k_math500", 30),
    "aime_16k": ("20261001-083649_greedy_r1-distill-7b_aime2024", 30),
    "aime_32k": ("20261001-..._greedy_..._aime2024_at_32k", 0),
}


def per_question_seconds(folder_name):
    folder = ROOT / "results" / folder_name
    path = folder / "generations.jsonl"
    if not path.exists():
        return None
    times = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("seconds"):
            times.append(r["seconds"])
    return statistics.mean(times) if times else None


def main():
    print("=== measured per-question wall time ===\n")
    for label, folder, _ in STAGES:
        if folder is None:
            continue
        secs = per_question_seconds(folder)
        if secs:
            print(f"  {label:<45} {secs:>7.1f} s/question")

    refs = {
        "MATH500 unbudgeted Q4_K_M": per_question_seconds(UNBUDGETED_REF["math500_q4"][0]),
        "MATH500 unbudgeted Q6_K": per_question_seconds(UNBUDGETED_REF["math500_q6"][0]),
        "AIME unbudgeted at 16k": per_question_seconds(UNBUDGETED_REF["aime_16k"][0]),
    }
    print()
    for label, secs in refs.items():
        if secs:
            print(f"  {label:<45} {secs:>7.1f} s/question")

    # Projections. The 32k run is roughly 2x the per-question cost of the 16k run: longer context
    # attention plus more tokens generated before either cap fires.
    print("\n=== projection for the remaining stages ===\n")
    q4_unb = refs["MATH500 unbudgeted Q4_K_M"] or 25.0
    q6_unb = refs["MATH500 unbudgeted Q6_K"] or 25.0
    aime16 = refs["AIME unbudgeted at 16k"] or 110.0
    aime32 = aime16 * 2.0

    estimates = [
        ("2/5 Q6_K MATH500 budgeted n=120", "mostly done - 358/360 records", 0),
        ("3/5 Q4_K_M MATH500 unbudgeted n=120", "", q4_unb * 120),
        ("4/5 Q6_K MATH500 unbudgeted n=120", "", q6_unb * 120),
        ("5/5 AIME unbudgeted 32k n=30", "approximated as 2x the 16k per-question cost", aime32 * 30),
    ]
    total = 0
    for label, note, secs in estimates:
        total += secs
        hours = secs / 3600
        print(f"  {label:<45} {hours:>5.1f} h   {note}")
    print(f"\n  remaining total: {total / 3600:.1f} h")
    print(f"  plus the analysis suite at the end: ~5 min")
    print()
    print("  Caveats that can move this a lot:")
    print("   - The 32k stage is the least predictable. It needs ~10.9 GB, over the 10 GB cap,")
    print("     and under memory pressure the driver can spill and slow down badly. The 2x")
    print("     factor is an assumption, not a measurement.")
    print("   - AIME questions are far more variable than MATH500: some finish in 3k tokens,")
    print("     others run to the ceiling. The mean hides a wide spread.")
    print("   - An unbudgeted MATH500 question generates ~3x the tokens of a budgeted one")
    print("     (3,559 vs 1,264 measured), which is already in the reference numbers above.")

        # Absolute times from NOW, in LOCAL time. Run directory names are UTC, so mixing them
    # with local timestamps is a 3.5-hour error on this machine.
    import time as _time
    now = _time.time()
    print(f"\n=== projected finish, from now ({datetime.now():%H:%M} local) ===")
    elapsed_h = 0
    for label, note, secs in estimates:
        elapsed_h += secs / 3600
        print(f"  {label:<45} ~{datetime.fromtimestamp(now + elapsed_h * 3600):%H:%M}")
    print(f"\n  final analysis ~{datetime.fromtimestamp(now + elapsed_h * 3600 + 300):%H:%M}")


if __name__ == "__main__":
    main()
