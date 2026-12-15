#!/usr/bin/env python3
"""Every relative markdown link in the repository must resolve to a file that exists.

A broken link is invisible until someone clicks it, and a reorganisation breaks an unknown number of
them. This is the check that makes a move safe: run it before, run it after, and the difference is the
damage.

It also flags links to documents that exist but are marked SUPERSEDED or WITHDRAWN, and links from a
document to itself, because those are the two ways a navigation graph rots without anything 404ing.

    python -u scripts/check_links.py
    python -u scripts/check_links.py --fix-guess   # report the path it would use, but do not write
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
SKIP_SCHEMES = ("http://", "https://", "mailto:", "#", "ftp://")

# Paths whose markdown is not ours to keep valid. `reference_papers/` is a teammate's literature
# survey and its links point into `taco.local/`, a host-local directory outside the repository, so
# those targets can never resolve here and the 7 broken links it contributes are pre-existing and
# out of scope. Excluding the SOURCE (not the target) keeps the check meaningful for our own docs,
# which is the whole point of running it.
EXCLUDE_SOURCES = ("reference_papers", "taco.local", "_lit", "_lit_tmp", "_tmp_litsurvey")


def md_files():
    return sorted(p for p in ROOT.rglob("*.md")
                  if ".git" not in p.parts
                  and not any(part in EXCLUDE_SOURCES for part in p.parts))


def strip_anchor(target: str) -> tuple[str, str]:
    if "#" in target:
        path, _, anchor = target.partition("#")
        return path, anchor
    return target, ""


def main(check_only: bool):
    files = md_files()
    broken = []
    self_links = []
    total_links = 0

    withdrawn = set()
    for p in files:
        try:
            head = "\n".join(p.read_text(encoding="utf-8").splitlines()[:12]).upper()
        except Exception:
            continue
        if "WITHDRAWN" in head or "SUPERSEDED" in head:
            withdrawn.add(p.resolve())

    to_withdrawn = []

    for f in files:
        try:
            text = f.read_text(encoding="utf-8")
        except Exception:
            continue
        for m in LINK.finditer(text):
            target = m.group("target")
            if target.startswith(SKIP_SCHEMES):
                continue
            total_links += 1
            path, _ = strip_anchor(target)
            if not path:
                continue
            resolved = (f.parent / path).resolve()
            rel = f.relative_to(ROOT)
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                broken.append((str(rel), target, "escapes the repository"))
                continue
            if not resolved.exists():
                # Try to find a document with the same basename, which is what a move breaks.
                guess = None
                stem = Path(path).stem
                cands = [q for q in files if q.stem == stem]
                if len(cands) == 1:
                    guess = str(cands[0].relative_to(ROOT))
                broken.append((str(rel), target, guess or "MISSING"))
                continue
            # A link is a SELF-link only if it names this file explicitly. `README.md -> DOCS.md`
            # is not one, and an earlier version of this check flagged it because it compared
            # resolved paths without checking that the target string pointed at the source at all.
            if resolved == f.resolve() and Path(path).name == f.name:
                self_links.append((str(rel), target))
            if resolved in withdrawn:
                to_withdrawn.append((str(rel), target))

    print(f"scanned {len(files)} markdown files, {total_links} relative links")
    print(f"\n## Broken links: {len(broken)}")
    for src, target, why in broken:
        line = f"  {src}  ->  {target}"
        if why != "MISSING":
            line += f"   [{why}]"
        print(line)
    print(f"\n## Self-links: {len(self_links)}")
    for src, target in self_links:
        print(f"  {src}  ->  {target}")
    print(f"\n## Links INTO a withdrawn/superseded document: {len(to_withdrawn)}")
    for src, target in to_withdrawn:
        print(f"  {src}  ->  {target}")

    ok = not broken
    print(f"\n{'=' * 78}")
    print("PASS: every relative link resolves" if ok else f"FAIL: {len(broken)} broken link(s)")
    print("=" * 78)
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix-guess", action="store_true")
    a = ap.parse_args()
    raise SystemExit(main(a.fix_guess))
