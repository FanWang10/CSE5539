"""Find any document still making the claim that the floor is regime-invariant.

The 7B's floor is 6.2% at a tight cap against 3.4% loose, while qwen3-4b's is 3.5% at both. An
earlier version of three documents said the floor was identical across all four cells, so this
greps for that claim in any form - a document nobody re-read is where it would survive.
"""
import re
from pathlib import Path

CLAIMS = [
    r"floor is identical",
    r"floor does not move with",
    r"3\.4% against 3\.4%",
    r"identical across (family|regime|all four)",
    r"property of \*\*the item set and the temperature\*\*",
]

files = sorted(list(Path(".").glob("*.md")) + list(Path("docs").glob("*.md")))
hits = []
for p in files:
    text = p.read_text(encoding="utf-8")
    for pat in CLAIMS:
        for m in re.finditer(pat, text, re.IGNORECASE):
            line_no = text[: m.start()].count("\n") + 1
            line = text.splitlines()[line_no - 1].strip()
            # Documents that explicitly narrate the correction are fine.
            ctx = text[max(0, m.start() - 400): m.start() + 200]
            if "was wrong" in ctx or "caught it" in ctx or "earlier version" in ctx:
                continue
            hits.append((str(p), line_no, pat, line[:100]))

print(f"checked {len(files)} markdown files")
if hits:
    print(f"\n{len(hits)} potentially stale claim(s):")
    for p, ln, pat, line in hits:
        print(f"  {p}:{ln}  [{pat}]")
        print(f"    {line}")
else:
    print("\nno document still asserts the regime-invariant floor claim")

print("\n--- the current figures, for reference ---")
print("  r1-distill-7b @2048 loose : 3.4%   [1.6, 5.6]   10 unstable")
print("  r1-distill-7b @256  tight : 6.2%   [3.9, 8.9]   19 unstable")
print("  qwen3-4b      @256  tight : 3.5%   [1.6, 5.7]   11 unstable")
print("  qwen3-4b      @2048 loose : 3.5%   [1.6, 5.7]   11 unstable")
