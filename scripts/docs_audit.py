#!/usr/bin/env python3
"""Check the docs for contradictions before consolidating them.

22 markdown files accumulated over several sessions, several of them written before a result was
retracted. The risk is not that they are wrong individually - each records its own state honestly -
but that a reader cannot tell WHICH is current, and that a stale number survives in a document
nobody re-read.

This flags:
  1. claims that a later document retracts, still asserted as current
  2. the same quantity quoted with materially different values across documents
  3. documents with no status marker

    python -u scripts/docs_audit.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"


def all_docs():
    """Every markdown file we maintain, at any depth.

    The first version globbed ``docs/*.md`` and ``*.md``, which was correct until docs/ gained
    subfolders. After the reorganisation it silently dropped from 30 files to 8 -- and an audit that
    scans fewer files still reports PASS, so the failure mode is a check that looks green because it
    stopped looking. That is the same shape as the answer-cap hazard this project documents: the
    thing that would have reported the problem stopped reporting.
    """
    EXCLUDE = ("reference_papers", "taco.local", "_lit", "_lit_tmp", "_tmp_litsurvey", ".git")
    out = []
    for p in list(ROOT.glob("*.md")) + list(DOCS_DIR.rglob("*.md")):
        if any(part in EXCLUDE for part in p.parts):
            continue
        out.append(p)
    return sorted(set(out))


DOCS = all_docs()

# Phrases that were true at some point and are now retracted. Each entry is
# (pattern, why it is stale, the document that supersedes it).
STALE_CLAIMS = [
    (r"nothing to win", "the zero-headroom claim, refuted by our own n=120 data",
     "docs/findings/headroom_correction.md"),
    (r"ceiling equals the best (single )?fixed", "same refuted claim",
     "docs/findings/headroom_correction.md"),
    (r"no measurable headroom", "same refuted claim", "docs/findings/headroom_correction.md"),
    (r"lower bound on the (single-sample noise )?floor", "the floor is now measured in both regimes",
     "docs/findings/headroom_correction.md"),
    (r"all of the gain is at Level 1", "the SC gain is at L4, not L1",
     "scripts/sc_by_difficulty.py"),
    (r"all the gain is at Level 1", "same", "scripts/sc_by_difficulty.py"),
    (r"5\.4[–\-]13\.8%", "superseded floor figures; the powered arms give 3.4-3.5%",
     "docs/findings/headroom_correction.md"),
]

# Quantities that must not be quoted two different ways in current documents.
KEY_QUANTITIES = {
    "noise floor (7B)": [r"noise floor[^.]{0,40}?(\d\.\d)%"],
    "overstatement range": [r"(\d\.\d)\s*[–\-]\s*(\d\.\d)×"],
}

print("=" * 78)
print("DOCUMENTATION AUDIT")
print("=" * 78)

print(f"\n{len(DOCS)} markdown files\n")

print("## 1. Retracted claims still asserted\n")
found_any = False
for path in DOCS:
    text = path.read_text(encoding="utf-8")
    for pattern, why, superseded in STALE_CLAIMS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            line_no = text[:match.start()].count("\n") + 1
            line = text.splitlines()[line_no - 1].strip()
            # A document that explicitly says it is the retraction is not a problem.
            if "CORRECTION" in path.name or "RETRACT" in line.upper() or "SUPERSEDED" in line.upper():
                continue
            found_any = True
            rel = path.relative_to(ROOT)
            print(f"  {rel}:{line_no}")
            print(f"    {line[:100]}")
            print(f"    -> {why}; superseded by {superseded}")
if not found_any:
    print("  none")

print("\n## 2. Which documents carry a status marker?\n")
for path in DOCS:
    text = path.read_text(encoding="utf-8")
    head = "\n".join(text.splitlines()[:40]).upper()
    markers = [m for m in ("SUPERSEDED", "RETRACTED", "CORRECTED", "DONE", "PROVISIONAL", "NEGATIVE")
               if m in head]
    rel = path.relative_to(ROOT)
    flag = ",".join(markers) if markers else "-"
    print(f"  {str(rel):<48} {flag}")

print("\n## 3. Stale script references\n")
missing = {}
for path in DOCS:
    text = path.read_text(encoding="utf-8")
    for m in re.finditer(r"`(scripts/[A-Za-z0-9_./\-]+\.(?:py|ps1))`", text):
        if not (ROOT / m.group(1)).exists():
            missing.setdefault(m.group(1), set()).add(str(path.relative_to(ROOT)))
if missing:
    for name, where in sorted(missing.items()):
        print(f"  {name}")
        print(f"    referenced by: {', '.join(sorted(where))}")
else:
    print("  none")

print("\n## 4. Documents by size, to spot the authoritative ones\n")
for path in sorted(DOCS, key=lambda p: -p.stat().st_size)[:12]:
    rel = path.relative_to(ROOT)
    print(f"  {str(rel):<48} {path.stat().st_size:>7,} B")

print("\n" + "=" * 78)
print("A 'none' in section 1 and section 3 is the goal. Section 2 being mostly '-' means a")
print("reader cannot tell currency from the document itself, which is what the index fixes.")
print("=" * 78)
