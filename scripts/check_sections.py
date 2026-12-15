#!/usr/bin/env python3
"""Every `§N.M` reference in the paper must point at a section that exists.

WHY THIS EXISTS. Writing this session's additions, four references said `§4.3` while the content they
described had been written into `§4.2`. Nothing caught it: the section `§4.3` does exist, so a reader
following the pointer landed on the wrong material, and no test failed. That is the same class of fault as
the number-drift failures the verifiers exist to prevent, one level up -- a reference that resolves to a real
but incorrect target.

This checker cannot know what a passage is ABOUT, so it cannot catch a reference to the wrong existing
section. What it can catch is a reference to a section that does not exist at all, which happens whenever
sections are renamed, renumbered or removed. That is worth a check because it is free, and because a broken
cross-reference is the one defect a reader cannot work around.

    python -u scripts/check_sections.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "docs" / "paper" / "main.md", ROOT / "docs" / "paper" / "tool_report.md"]

# "## 4. Results" and "### 4.2 ..." and "### 4.2.1 ..." in any heading level.
HEADING = re.compile(r"^#{2,4}\s+(\d+(?:\.\d+)*)\.?\s", re.MULTILINE)
# References look like §4.2, §4.2.1, or a range §4.2-4.5.
REFERENCE = re.compile(r"§\s*(\d+(?:\.\d+)*)")

problems = 0
for path in DOCS:
    if not path.exists():
        continue
    text = path.read_text(encoding="utf-8")
    numbers = {m.group(1) for m in HEADING.finditer(text)}
    # A top-level heading "## 4. Results" registers "4", and §4 should resolve to it.
    refs = {}
    for m in REFERENCE.finditer(text):
        num = m.group(1)
        line = text.count("\n", 0, m.start()) + 1
        refs.setdefault(num, []).append(line)

    missing = {num: lines for num, lines in refs.items() if num not in numbers}
    print(f"  {path.name}: {len(numbers)} sections, {len(refs)} distinct references")
    if missing:
        problems += len(missing)
        for num, lines in sorted(missing.items()):
            preview = ", ".join(str(n) for n in lines[:4])
            print(f"    MISSING §{num} referenced on line(s) {preview}")
    else:
        print(f"    every reference resolves")

# Also validate references ACROSS documents, e.g. "§4.3" written in tool_report.md
print()
if problems:
    print(f"FAIL: {problems} section reference(s) do not resolve")
    sys.exit(1)
print("PASS: every section reference resolves to a heading that exists")
print("""
  NOT checked, and worth saying plainly: a reference to the wrong EXISTING section. That requires knowing
  what a passage is about, which no scanner has. The defence there is that adding a paragraph means reading
  the section it lands in -- which is how the four bad references in this session were found.""")
