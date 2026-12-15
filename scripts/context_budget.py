"""Can we run the hard sets at a larger context? Check the measured VRAM budget.

AIME truncates 37% of generations at 16k, so a larger window is the natural fix. This reports
whether one fits, using the measured context sweep rather than an estimate.
"""
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import models as m

CAP_MB = 10000  # self-imposed; the GPU has 12 GB

# Measured with an f16 KV cache for r1-distill-7b. Per-token KV cost is linear in context.
MEASURED = [(8192, 9463), (12288, 9707), (16384, 9947), (20480, 10183), (32768, 10903)]

spec = m.spec("r1-distill-7b")
print(f"r1-distill-7b: current ctx={spec['ctx']}, measured {spec['vram_mb']:,} MB")
print(f"self-imposed cap: {CAP_MB:,} MB   (GPU has 12 GB)\n")

print("measured context sweep, f16 KV cache:")
for ctx, vram in MEASURED:
    mark = "OVER CAP" if vram > CAP_MB else "within cap"
    print(f"  ctx={ctx:>6}  {vram:>7,} MB  {mark}")

# Fit the linear slope so an arbitrary context can be costed.
base_ctx, base_vram = MEASURED[2]
slope = (MEASURED[-1][1] - MEASURED[0][1]) / (MEASURED[-1][0] - MEASURED[0][0])
print(f"\nslope from the measurements: {slope * 1000:.2f} MB per 1,000 tokens of context")

print("\n=== what a larger window would cost ===")
for ctx in (20480, 24576, 32768):
    projected = base_vram + slope * (ctx - base_ctx)
    verdict = "fits" if projected <= CAP_MB else f"exceeds the cap by {projected - CAP_MB:,.0f} MB"
    print(f"  ctx={ctx:>6}  ~{projected:>7,.0f} MB  {verdict}")

print("\n=== options for fitting 32k ===")
print("  1. quantized KV cache - RULED OUT: q4_0 corrupts this model (token salad,")
print("     non-terminating), q8_0 fails to load. Measured, not assumed.")
print("  2. a smaller model - the 1.5B fits 32k (6,189 MB) but cannot solve AIME at all,")
print("     so it cannot test the truncation question.")
print(f"  3. accept {MEASURED[-1][1]:,} MB for 32k, which is {MEASURED[-1][1] - CAP_MB:,} MB over")
print("     the self-imposed cap but still under the 12 GB the card physically has.")
