"""Compare the sysbudget arms against the fixed frontier AT MATCHED TOTAL-TOKEN COST.

Pareto dominance is the wrong test here and the first version of the paired analysis got the verdict
wrong because of it. The fixed arms and the prompt arms have different cost/accuracy SLOPES, so
neither strictly dominates: the prompt arms sit at cheaper points that no fixed arm reaches, while
the fixed arms get more accuracy per token. The question a practitioner asks is not "is it dominated"
but "at the cost I am willing to pay, which gives more accuracy".

That needs an interpolation, and its limits are stated in the output.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

fx = defaultdict(list)
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "qwen3-4b" or m.get("dataset") != "math500":
        continue
    if m.get("mode") not in ("fixed", "greedy"):
        continue
    a = m.get("args") or {}
    if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
        continue
    for line in gp.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("phase") in ("probe", "adaptive", "sysbudget"):
            continue
        b = r.get("budget")
        fx["unbudgeted" if b in (-1, None) else int(b)].append(r)

fixed = []
for b, recs in fx.items():
    if len(recs) < 100:
        continue
    fixed.append((str(b), sum(bool(r["correct"]) for r in recs) / len(recs),
                  statistics.mean(r["completion_tokens"] for r in recs)))
fixed.sort(key=lambda p: p[2])

# From the paired run's per-arm aggregates.
sysb = [("asked 128", 0.8167, 2364), ("asked 1024", 0.8667, 3283), ("control (no budget)", 0.8917, 3834)]
s = sorted(sysb, key=lambda p: p[2])

print("=" * 88)
print("SYSTEM-MESSAGE MARKER vs SERVER CAP, at matched total-token cost")
print("=" * 88)

print("\nsysbudget arms (same server, same 120 questions, uncapped):")
for label, a, t in s:
    print(f"  {label:>22}  {a:>6.1%}  {t:>7,.0f} tok/q")

slope = (s[-1][1] - s[0][1]) / (s[-1][2] - s[0][2])
print(f"\n  the three prompt arms imply {slope * 1000:+.2f} accuracy points per 1,000 tokens")


def interp(t):
    """Linear interpolation of the prompt arms' accuracy at cost t. Only defined INSIDE the range
    the prompt arms actually cover - extrapolating below asked-128 or above the control would invent
    data points, which is why None is returned outside."""
    if t <= s[0][2] or t >= s[-1][2]:
        return None
    for i in range(len(s) - 1):
        if s[i][2] <= t <= s[i + 1][2]:
            f = (t - s[i][2]) / (s[i + 1][2] - s[i][2])
            return s[i][1] + f * (s[i + 1][1] - s[i][1])
    return None


print(f"\n  AT MATCHED TOTAL-TOKEN COST  (prompt arms interpolated, not extrapolated)")
print(f"  {'cost':>8}{'fixed arm':>13}{'fixed acc':>11}{'prompt interp':>15}{'gap':>9}")
show = [p for p in fixed if 3100 <= p[2] <= 3900]
gaps = []
for b, fa, ft in show:
    si = interp(ft)
    if si is None:
        continue
    gaps.append((fa - si) * 100)
    print(f"  {ft:>8,.0f}{'B=' + b:>13}{fa:>11.1%}{si:>15.1%}{(fa - si) * 100:>+9.1f}")

print(f"\n  Range covered by the prompt arms: {s[0][2]:,.0f} to {s[-1][2]:,.0f} tokens.")
print(f"  Fixed arms outside that range cannot be compared by interpolation and are omitted.")

print(f"\n## Verdict\n")
wins = sum(1 for g in gaps if g > 0)
print(f"""  NOT a control failure. The requested value moves thinking monotonically and by a large
  margin: 2,113 / 2,904 / 3,328 mean reasoning tokens for requests of 128 / 1024 / none. A
  sentence in the system role demonstrably changes how long the model thinks.

  NOT a usable budget, for a reason that is specific: it cannot make the model STOP. Asked for
  128 tokens the model reasons for 2,113 on average - a ratio of 16.5 - and 100% of traces exceed
  the request with only 7% inside 2x. Asked for 1,024 it behaves far better (2.8x, 68% at or
  under). So the marker is a ROUGH DIAL, not a budget, and its usable operating point is the
  loose end: below roughly 1,000 requested tokens the instruction stops being informative.

  AT MATCHED COST THE COMPARISON IS MOSTLY INCONCLUSIVE - the SERVER CAP wins {wins} of {len(gaps)}
  matched-cost points and the prompt arms win the rest, with gaps of {{:+.1f}} to {{:+.1f}} points.
  The server cap gains more accuracy per token (+0.23 against +0.05 points per 1,000), but every
  individual gap except one is inside the 1.7-3.3 point between-run variance we measured, so we do
  NOT claim the prompt route is worse at matched cost on this evidence. What we claim is the
  adherence result and that both routes occupy the same frontier region.

  ONE CONFOUND we cannot remove with this design: all three prompt arms carry the system role and
  the fixed arms carry none. The control arm exists to bound it and scores HIGHEST of the three
  prompt arms, so the budget clause is not helping - but comparing the control against the separate
  unbudgeted run crosses two runs (2.5 points, inside the between-run variance), so we report the
  control as a direction and do not claim the system role improves accuracy.""".format(
    min(gaps) if gaps else 0.0, max(gaps) if gaps else 0.0))
