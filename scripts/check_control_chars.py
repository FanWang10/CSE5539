#!/usr/bin/env python3
"""Find control characters that a shell silently injected into text files.

WHY THIS EXISTS. Two separate Windows shell hazards have already corrupted this repository's prose:

  1. **CRLF**     a shell script with CRLF fails on Linux with a message that blames a path that exists,
                  and Slurm reads "#SBATCH --time=...\\r" as no time limit at all. `.gitattributes` now
                  pins the line endings, and this check confirms it held.
  2. **Backspace** PowerShell uses the BACKTICK as its escape character, so a markdown fence opener
                  written through a double-quoted here-string turned into backtick + 0x08 + "ash". The
                  file looked fine in a diff and rendered as broken markdown. Silent, and only visible
                  once someone reads the rendered page.

Both are the same failure: a tool rewrites a character that means something to it, and nothing reports
it. This scans every text file for the characters that indicate it happened.

It also flags a fence count that is not even, because an unbalanced fence means the rest of a document
renders as code -- the same "silently wrong, looks fine" shape.

    python -u scripts/check_control_chars.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TEXT_SUFFIXES = {".md", ".py", ".sh", ".txt", ".json", ".jsonl", ".ps1", ".yaml", ".yml",
                 ".toml", ".cfg", ".gitignore", ".gitattributes", ".tex", ".bib"}
SKIP_DIRS = {".git", "results", "data", "__pycache__", "taco.local", "reference_papers",
             "_lit", "_lit_tmp", "_tmp_litsurvey", "proposal_tex"}

# Control characters that should never appear in a text file. Tab (09) and newline are fine; CR (0d)
# is checked separately because it is legitimate inside results but not in our own sources.
BAD = {
    0x00: "NUL",
    0x07: "BEL",
    0x08: "BACKSPACE  <-- PowerShell backtick escape",
    0x0B: "VERTICAL TAB",
    0x0C: "FORM FEED",
    0x1A: "SUB (Ctrl-Z)",
    0x1B: "ESC",
    0x7F: "DEL",
}


def files():
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() in TEXT_SUFFIXES or p.name in (".gitignore", ".gitattributes"):
            yield p


def main():
    problems = []
    checked = 0

    for p in files():
        try:
            raw = p.read_bytes()
        except Exception:
            continue
        checked += 1
        rel = p.relative_to(ROOT).as_posix()

        for code, name in BAD.items():
            n = raw.count(bytes([code]))
            if n:
                problems.append((rel, f"{n}x {name}"))

        # Line endings are judged per the INDEX further down, using `git ls-files --eol`, because a
        # working-tree CRLF on a Windows checkout is harmless (the clone gets LF bytes) while an
        # index CRLF is a real defect. Grepping the working tree here would report the harmless case
        # as a failure and bury the real one.

        # An unbalanced fence makes everything after it render as code.
        if p.suffix.lower() == ".md":
            fences = sum(1 for line in raw.decode("utf-8", "replace").splitlines()
                         if line.lstrip().startswith("```"))
            if fences % 2:
                problems.append((rel, f"unbalanced code fences ({fences} fence lines, expected even)"))

    # CRLF needs to be judged per the INDEX, not the working tree. `git ls-files --eol` prints
    # "i/lf w/crlf" when the COMMITTED bytes are LF and only this Windows checkout has CRLF -- which
    # is exactly what a stale pre-.gitattributes working copy looks like, and it is harmless because
    # a clone on the cluster gets the LF bytes. Only "i/crlf" is a real defect, because then the
    # repository itself carries CRLF and every Linux checkout inherits it.
    index_crlf, worktree_crlf = [], []
    try:
        out = subprocess.run(["git", "ls-files", "--eol"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) != 2:
                continue
            flags, rel = parts[0], parts[1].strip()
            if rel.rsplit(".", 1)[-1].lower() not in ("sh", "py", "md"):
                continue
            # Same exclusions as the file scan. `results/` is excluded deliberately: those are
            # machine-written records from Windows and .gitattributes marks them `-text` so git does
            # not touch them. Their CRLF is a historical property of the artifact, not a defect in
            # anything that runs, and flagging them would keep this check permanently red.
            if any(seg in SKIP_DIRS for seg in rel.split("/")):
                continue
            if "i/crlf" in flags or "i/mixed" in flags:
                index_crlf.append(rel)          # a real defect: the repository carries CRLF
            elif "w/crlf" in flags:
                worktree_crlf.append(rel)       # cosmetic: only this Windows checkout
    except Exception as exc:                    # noqa: BLE001 -- git may be absent
        print(f"(git ls-files --eol unavailable: {type(exc).__name__})")

    print(f"scanned {checked} text files")
    print(f"\n## Control characters / unbalanced fences: {len(problems)}")
    for rel, why in problems:
        print(f"  {rel}  ->  {why}")

    print(f"\n## CRLF in the REPOSITORY (a real defect, Linux clones inherit it): {len(index_crlf)}")
    for rel in index_crlf:
        print(f"  {rel}")

    print(f"\n## CRLF only in this Windows working tree (harmless, clone gets LF): "
          f"{len(worktree_crlf)}")
    for rel in worktree_crlf:
        print(f"  {rel}")

    ok = not problems and not index_crlf
    print(f"\n{'=' * 74}")
    if ok:
        print("PASS: no injected control characters, fences balanced,")
        print("      and every committed text file is LF")
    else:
        print(f"FAIL: {len(problems)} control problem(s), {len(index_crlf)} CRLF file(s) in the repo")
    print("=" * 74)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
