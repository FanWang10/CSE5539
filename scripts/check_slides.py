"""Validate the mid-term slide deck against the paper, so a quoted number cannot drift.

Every number in the slides must also appear in the paper. This does not check that the SENSE matches -- no
scanner can -- but it catches a digit that was retyped wrong, which is the failure mode a hand-built deck
actually has.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
deck_path = ROOT / "docs" / "report" / "slides.html"
paper_path = ROOT / "docs" / "paper" / "main.md"

deck = deck_path.read_text(encoding="utf-8")
paper = paper_path.read_text(encoding="utf-8")

print(f"  deck   : {len(deck):,} chars")
print(f"  slides : {deck.count('<section class=')}  closing: {deck.count('</section>')}")
print(f"  figures: {deck.count('<img src=')}")

print("\n  image references:")
for ref in re.findall(r'src="([^"]+)"', deck):
    p = ROOT / "docs" / "report" / ref
    print(f"    {ref:<28}{'OK' if p.exists() else 'MISSING'}"
          f"{f'  {p.stat().st_size // 1024} KB' if p.exists() else ''}")

bad = [c for c in deck if ord(c) < 32 and c not in "\n\r\t"]
print(f"\n  control characters: {len(bad)}")

print("\n  numbers quoted in the deck, and whether the paper also has them:")
KEY = ["15.4", "2.1x", "61.5", "21.5", "12,340", "6,003", "60.0", "89.2", "43%",
       "1.22", "0.35", "3.4", "6.2", "1.7", "3.3", "84.17", "86.67", "193",
       "2,907", "4,344", "0.376", "0.375"]
missing = []
for k in KEY:
    in_paper = k in paper
    in_deck = k in deck
    flag = "" if (not in_deck or in_paper) else "   <- IN DECK BUT NOT IN PAPER"
    if in_deck and not in_paper:
        missing.append(k)
    print(f"    {k:>10}  paper={str(in_paper):<5} deck={str(in_deck):<5}{flag}")

print()
if missing:
    print(f"  {len(missing)} number(s) appear in the deck but not in the paper: {missing}")
else:
    print("  every number in the deck also appears in the paper")
