#!/usr/bin/env python3
"""Repair every relative markdown link after the docs/ reorganisation.

The move broke 61 links. This rebuilds each one from the file's NEW location, using a basename ->
canonical-path map, and only rewrites the ones that are actually broken -- so it cannot silently
alter a link that still works.

Basename collisions are REFUSED rather than guessed: `README.md` exists both at the repository root
and in docs/, so a bare `README.md` in a link is ambiguous and rewriting it to the wrong one would
turn a working link into a broken one. Those are listed for a human decision.

    python -u scripts/fix_links.py --plan
    python -u scripts/fix_links.py --apply
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_SOURCES = ("reference_papers", "taco.local", "_lit", "_lit_tmp", "_tmp_litsurvey")
LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)(?P<tail>\s+\"[^\"]*\")?\)")
SKIP_SCHEMES = ("http://", "https://", "mailto:", "#", "ftp://")


# Links written before the reorganisation, where the file was RENAMED rather than just moved.
# Without this the repair refuses every link whose target stem genuinely changed, and refusing is the
# correct default: a guess that lands on the wrong file turns a broken link into a wrong one, which is
# worse because it looks fine.
ALIASES = {
    "final_project_requirements": "requirements",
    "paper_draft": "main",
    "tool_paper": "tool_report",
    "paper_plan": "plan",
    "positioning": "prior_work",
    "budget_prediction_positioning": "budget_prediction",
    "mid_reasoning_budget_positioning": "mid_reasoning_budget",
    "effort_control_positioning": "effort_control",
    "difficulty_classifier_assessment": "difficulty_classifier",
    "budget_cliff": "budget_cliff_withdrawn",
    "findings": "findings_log",
    "requirements_compliance": "compliance",
    "refs_cache": "_refs_cache",
}


def md_files():
    return sorted(p for p in ROOT.rglob("*.md")
                  if ".git" not in p.parts
                  and not any(part in EXCLUDE_SOURCES for part in p.parts))


def build_index():
    """lowercased stem -> list of paths, for every file a link could legitimately point at.

    Keyed on the STEM, lowercased. The reorganisation renamed files to lowercase, so every link that
    still says `TRAINING_LADDER.md` has to find `training_ladder.md`; matching on the exact basename
    found nothing and refused all 61 repairs. Matching on the stem also handles a link written with a
    different case or without the extension in the displayed text.
    """
    idx = {}
    for p in ROOT.rglob("*"):
        if not p.is_file() or ".git" in p.parts:
            continue
        if any(part in EXCLUDE_SOURCES for part in p.parts):
            continue
        idx.setdefault(p.stem.lower(), []).append(p)
    return idx


def main(apply: bool):
    index = build_index()
    files = md_files()
    fixes = []
    refused = []

    for f in files:
        text = f.read_text(encoding="utf-8")
        for m in LINK.finditer(text):
            target = m.group("target")
            if target.startswith(SKIP_SCHEMES):
                continue
            path, sep, anchor = target.partition("#")
            if not path:
                continue
            resolved = (f.parent / path).resolve()
            if resolved.exists():
                continue
            stem = Path(path).stem.lower()
            stem = ALIASES.get(stem, stem)
            cands = index.get(stem, [])
            # Prefer a candidate whose extension matches the one the link used. `LENGTH_SIGNAL.md`
            # collides with `scripts/length_signal.py`, and without this preference every such link
            # is refused as ambiguous even though the right answer is obvious. Genuine ambiguity --
            # two files with the SAME extension -- is still refused.
            want_ext = Path(path).suffix.lower()
            same_ext = [c for c in cands if c.suffix.lower() == want_ext]
            if same_ext:
                cands = same_ext
            # Then prefer the candidate that shares the most directory COMPONENTS with the path the
            # link named. `docs/paper/plan.md` collides with a root-level `PLAN.md`, and a
            # "is it under the linking file's directory" test cannot tell them apart because
            # everything is under the repository root -- the first version of this filter kept BOTH
            # and still refused. Comparing the named path's components picks the right one: the link
            # said docs/, and docs/paper/plan.md is the candidate that lives in docs/.
            want_parts = [p.lower() for p in Path(path).parent.parts if p not in (".", "")]
            if want_parts:
                def overlap(c):
                    # MUST compare repository-relative components. The first version used
                    # ``c.parent.parts``, which is ABSOLUTE ("C:\\Users\\...\\docs\\paper"), so its last
                    # component was "paper" and never matched the named path's "docs" -- every
                    # candidate scored 0 and the preference did nothing.
                    try:
                        rel = c.parent.resolve().relative_to(ROOT)
                    except ValueError:
                        return -1
                    parts = [p.lower() for p in rel.parts]
                    n = 0
                    while n < len(want_parts) and n < len(parts) \
                            and parts[-1 - n] == want_parts[-1 - n]:
                        n += 1
                    return n
                best = max(overlap(c) for c in cands)
                if best > 0:
                    cands = [c for c in cands if overlap(c) == best]
            if len(cands) == 1:
                new = Path(__import__("os").path.relpath(cands[0], f.parent)).as_posix()
                if sep:
                    new += "#" + anchor
                fixes.append((f, target, new))
            elif len(cands) == 0:
                refused.append((f, target, "no file with that name anywhere"))
            else:
                opts = ", ".join(str(c.relative_to(ROOT)) for c in cands)
                refused.append((f, target, f"ambiguous: {opts}"))

    print(f"repairable: {len(fixes)}   refused: {len(refused)}")
    print("\n## Repairs")
    for f, old, new in fixes:
        print(f"  {f.relative_to(ROOT)}")
        print(f"      {old}  ->  {new}")
    if refused:
        print("\n## Refused (need a human decision)")
        for f, old, why in refused:
            print(f"  {f.relative_to(ROOT)}  ->  {old}   [{why}]")

    if not apply:
        return 0

    per_file = {}
    for f, old, new in fixes:
        per_file.setdefault(f, []).append((old, new))
    for f, pairs in per_file.items():
        text = f.read_text(encoding="utf-8")

        def sub(m):
            t = m.group("target")
            for old, new in pairs:
                if t == old:
                    return m.group(0).replace(f"({old}", f"({new}", 1)
            return m.group(0)

        f.write_text(LINK.sub(sub, text), encoding="utf-8", newline="\n")
    print(f"\nrewrote {len(per_file)} files")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    raise SystemExit(main(a.apply))
