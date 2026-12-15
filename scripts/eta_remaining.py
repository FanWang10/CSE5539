"""ETA for the remaining sweep, from measured AIME throughput."""
import json
import statistics
from pathlib import Path

folder = sorted(Path("results").glob("*aime_combined*"))[-1]
rows = [json.loads(l) for l in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()]
durations = [r["seconds"] for r in rows if r.get("seconds")]
mean = statistics.mean(durations) if durations else 197.0
print(f"measured on {folder.name}: {len(rows)} records, mean {mean:.1f} s/question\n")

# Stage list from scripts/run_remaining.ps1.
STAGES = [
    ("1/5 AIME combined B=1024 n=120", 120, mean),
    ("2/5 AIME combined B=2048 n=120", 120, mean),
    ("3/5 AIME combined unbudgeted n=120", 120, mean * 1.15),
    ("4/5 Qwen3-4B MATH500 B=128/256/512 n=120", 360, 12.0),
    ("4b  Qwen3-4B MATH500 unbudgeted n=120", 120, 20.0),
    ("5/5 Qwen3-4B AIME B=1024/2048 n=120", 240, mean * 0.65),
]

total = 0.0
print(f"{'stage':<45}{'questions':>10}{'est hours':>11}{'cumulative':>12}")
for label, n, per in STAGES:
    hours = n * per / 3600
    total += hours
    print(f"{label:<45}{n:>10}{hours:>11.1f}{total:>12.1f}")
print(f"\n  total: {total:.1f} hours")

from datetime import datetime, timedelta
print(f"  starting 2026-10-02 20:22 local, finishing about "
      f"{(datetime(2026, 10, 2, 20, 22) + timedelta(hours=total)):%Y-%m-%d %H:%M}")
print()
print("  Assumptions, stated because the arithmetic is only as good as them:")
print("   - AIME per-question cost is measured, and holds across budgets. The unbudgeted arm is")
print("     priced 15% higher because it averages more tokens.")
print("   - Qwen3-4B at 101.7 tok/s versus the 7B's 67.4 is priced from the registry, assuming")
print("     the same generation length. Untested, so those two stages are the softest estimates.")
print("   - No crashes. Each stage asserts the GPU is idle before starting, so a crash aborts the")
print("     chain rather than corrupting it, and completed records survive.")
