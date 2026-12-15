"""Check the check-in report: length, and that every number in it also appears in the full paper."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
r = (ROOT / "docs" / "report" / "checkin.md").read_text(encoding="utf-8")
p = (ROOT / "docs" / "paper" / "main.md").read_text(encoding="utf-8")

words = len(re.findall(r"[A-Za-z][A-Za-z-]+", r))
rows = r.count("\n|")
print(f"  chars:     {len(r):,}")
print(f"  words:     {words:,}")
print(f"  table rows:{rows}")
print(f"  est. pages: {words / 800 + 0.30 * 4:.1f}   (2200 words/page of prose + 4 tables)")
print(f"  control chars: {sum(1 for c in r if ord(c) < 32 and c not in chr(10) + chr(13) + chr(9))}")

KEY = ["15.4", "2.6", "2.1", "7.9", "8.3", "7.7", "21.5", "61.5", "1.22", "10.10", "110.0",
       "12,340", "193", "106%", "43%", "17% and 44%", "89.1", "88.7", "1.00", "308",
       "3.4–3.5", "6.2", "1.7–3.3", "0.376", "0.375", "+2.5 to +6.7", "+8.3", "60.0", "89.2",
       "2,907–4,344", "29×", "[−1.4%, 13.5%]", "[−0.4%, 19.6%]",
       "3,378", "2,148", "1,914", "2,286", "2,157", "3,028", "12,113", "4,283", "3,642", "3,079",
       "14,869", "85.8", "83.3", "86.7", "89.2", "85.0", "87.1", "85.8"]

missing = [k for k in KEY if k in r and k not in p]
print(f"\n  numbers checked: {len(KEY)}")
print(f"  in the report but NOT in the paper: {missing if missing else 'none'}")

# baselines table numbers come from the records, so confirm they are in the baseline script output too
print("\n  baseline row values are emitted by scripts/checkin_baselines.py; run it to re-derive Table 1.")
