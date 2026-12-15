"""Verify every quantitative claim in Mid_point_Report_tex/main.tex against the paper and the records.

The .tex compiles to 4 pages with clean citations, so the risk is not formatting -- it is a number in the report
that the paper does not support. This extracts the claims that are specific enough to check and reports, for
each, whether the same figure appears in docs/paper/main.md.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
tex = (ROOT / "Mid_point_Report_tex" / "main.tex").read_text(encoding="utf-8")
paper = (ROOT / "docs" / "paper" / "main.md").read_text(encoding="utf-8")

# Each entry: (human label, a string that must appear in the .tex, the strings that would support it in the paper)
CLAIMS = [
    ("relocation lambda range", "0.35 and 61.5", ["0.35", "61.5"]),
    ("answer share at 128", "94\\%", ["94%"]),
    ("answer share unbudgeted", "against 10\\% unbudgeted", ["10%"]),
    ("answer inflation factor", "5.0$--$7.9", ["5.0× to 7.9×", "5.0–7.9", "1.2× to 7.9×"]),
    ("overstatement 2.1", "2.1\\times", ["2.1×", "2.1x"]),
    ("overstatement 15.4", "15.4\\times", ["15.4×", "15.4x"]),
    ("overstatement 2.6", "2.6\\times", ["2.6×", "2.6x"]),
    ("B=64 interval low", "-1.4,13.5", ["−1.4%, 13.5%", "[-1.4%, 13.5%]", "−1.4"]),
    ("flip range 17-44", "17\\% and 44\\%", ["17% and 44%", "17–44%"]),
    ("worst case trace", "12,340", ["12,340"]),
    ("worst case pct", "106\\%", ["106%"]),
    ("noise floor cells", "3.4--3.5", ["3.4–3.5", "3.4-3.5"]),
    ("noise floor fourth", "6.2\\%", ["6.2%"]),
    ("whole arm reruns", "1.7--3.3", ["1.7–3.3", "1.7-3.3"]),
    ("between budget", "6.7--14.2", ["6.7–14.2", "6.7-14.2"]),
    ("oracle MATH500 low", "+2.5", ["+2.5"]),
    ("oracle MATH500 high", "+6.7", ["+6.7"]),
    ("oracle AIME", "+8.3", ["+8.3"]),
    ("QwQ B=1024", "60.0\\%", ["60.0%"]),
    ("QwQ unbudgeted", "89.2\\%", ["89.2%"]),
    ("escape fraction", "0/0/0/3/33/69", ["0/0/0/3/33/69", "69%"]),
    ("corrected 4B saving", "6.4\\%", ["6.4%"]),
    ("QwQ llama points", "25.8-point", ["25.8"]),
    ("QwQ vLLM points", "18.3 points", ["18.3"]),
    ("7B headline saving", "32.3\\%", ["32.3%"]),
    ("headline interval", "\\pm6", ["6-point", "±6", "+-6"]),
    ("AIME truncation", "47 of 240", ["47 of 240", "47/240"]),
    ("correction check", "0.376", ["0.376"]),
    ("correction check 2", "0.375", ["0.375"]),
    ("L1 total saving", "88.7\\%", ["88.7%"]),
    ("L1 overstatement", "1.00\\times", ["1.00×", "1.00x"]),
    ("lambda ratio", "308\\times", ["308"]),
    ("baseline greedy 7B acc", "85.8", ["85.8"]),
    ("baseline greedy 7B tok", "3,378", ["3,378"]),
    ("baseline SC 7B tok", "12,113", ["12,113"]),
    ("baseline SC 4B tok", "14,869", ["14,869"]),
    ("SC gain", "1.1 points", ["1.1"]),
    ("SC ratio", "3.6\\times", ["3.6×", "3.6x"]),
    ("AIME question count", "only 30 questions", ["30 questions", "n=30"]),
]

missing_in_tex, unsupported = [], []
for label, tex_pat, paper_pats in CLAIMS:
    in_tex = tex_pat in tex
    in_paper = any(p in paper for p in paper_pats)
    if not in_tex:
        missing_in_tex.append(label)
    if in_tex and not in_paper:
        unsupported.append((label, tex_pat, paper_pats))

print(f"  claims checked: {len(CLAIMS)}")
print(f"  claim text not found in the .tex: {len(missing_in_tex)}")
for m in missing_in_tex:
    print(f"    - {m}  (the .tex may phrase it differently)")
print(f"\n  in the .tex but NOT supported by the paper: {len(unsupported)}")
for label, tp, pp in unsupported:
    print(f"    ! {label}: .tex has {tp!r}, paper searched for {pp}")

# Report the claims the .tex makes that our NEWER work does not contain at all.
print("\n  newest results present in the .tex?")
for label, probe in [("cost-side headroom (accuracy-safe oracle)", "accuracy-safe"),
                     ("oracle beats always-cap", "worth $1.2$--$2.5"),
                     ("held-out predictor AUC", "AUC"),
                     ("abort break-even", "abort")]:
    print(f"    {label:<44}{'YES' if probe in tex else 'NO  <-- missing'}")
