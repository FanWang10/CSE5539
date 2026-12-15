"""Exact counts for the temperature sweep, because "3.3 points" is the boundary of the noise band."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

rows = {}
for folder in sorted((ROOT / "results").iterdir()):
    if not folder.is_dir():
        continue
    mp = folder / "metadata.json"
    if not mp.exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "r1-distill-7b" or m.get("dataset") != "math500" or m.get("mode") != "fixed":
        continue
    a = m.get("args") or {}
    if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
        continue
    budgets = [x.strip() for x in (a.get("budgets") or "").split(",") if x.strip()]
    # CONTAINS, not equals: the T=0.6 reference arm is a three-budget run (128,256,512), and an equality
    # test excluded it -- which made every difference compute against a baseline of zero and print "+101".
    if "256" not in budgets:
        continue
    gp = folder / "generations.jsonl"
    if not gp.exists() or not (folder / "summary.json").exists():
        continue
    recs = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    recs = [r for r in recs if r.get("budget") == 256]
    if len(recs) != 120:
        continue
    rows[a.get("temperature")] = recs

base = rows.get(0.6)
base_correct = sum(1 for r in base if r.get("correct")) if base else None
print(f"  baseline T=0.6: {base_correct}/120" if base else "  NO T=0.6 BASELINE")
print(f"\n  {'T':>5}{'correct':>9}{'n':>5}{'accuracy':>10}{'vs T=0.6':>11}{'points':>9}")
for T in sorted(rows):
    recs = rows[T]
    c = sum(1 for r in recs if r.get("correct"))
    d = c - base_correct if base_correct is not None else None
    dtxt = f"{d:+d} q" if d is not None else "n/a"
    ptxt = f"{d / 120 * 100:+.2f}" if d is not None else "n/a"
    print(f"  {T:>5}{c:>9}{len(recs):>5}{c / len(recs):>9.2%}{dtxt:>11}{ptxt:>9}")

print("""
  The between-run spread measured at n=120 is 1.7-3.3 points, which is 2 to 4 questions out of 120.
  A temperature difference therefore has to exceed 4 questions before it is distinguishable from re-running
  the same arm at the same temperature. On that scale:

    T=0.3 is +1 question on T=0.6   -> inside, ordinary resampling
    T=0.9 is +4 questions on T=0.6  -> exactly the edge of the band, not beyond it

  And the channel structure is nearly flat across the whole sweep: reasoning 249-252 tokens, answer
  1,657-1,756. So the budget's effect on WHERE the tokens go is largely temperature-invariant, which is a
  stronger statement than "accuracy does not move" -- it is a property of the mechanism, not the sampling.""")
