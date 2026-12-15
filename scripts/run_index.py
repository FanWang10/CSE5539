#!/usr/bin/env python3
"""One place that decides which run directories count as valid measurements.

Kept separate from `analyze.py` so analysis, signal, and audit scripts can share it without
importing each other. The rule exists because a run can produce a *plausible* wrong number and
then be cited:

  * a directory holding `REJECTED.md` is an invalid measurement kept only as a record
  * a directory holding `_archive` in its path was a smoke test or an abandoned attempt
  * `analysis` is the output folder, not a run

The first alloc-only attempt is the motivating case: it reports 83.3% at 4,430 tok/query while
having measured a fixed ~4,096-token generate, because its probe budget sat above every
allocation and nothing was ever reused. Without this filter it would appear as a legitimate arm
in the tables, the oracle bounds, and the signal statistics.
"""

from __future__ import annotations

from pathlib import Path

REJECT_MARKER = "REJECTED.md"
# A run that was replaced mid-flight for a configuration reason: valid as far as it went, but not
# a complete arm and not comparable to the run that superseded it. Excluded like a rejection.
SUPERSEDED_MARKER = "SUPERSEDED.md"


def is_rejected(folder: Path) -> bool:
    return (folder / REJECT_MARKER).exists() or (folder / SUPERSEDED_MARKER).exists()


def is_archived(folder: Path) -> bool:
    return "_archive" in folder.parts


def is_run(folder: Path) -> bool:
    """True when a directory should be treated as a valid measurement."""
    if not folder.is_dir():
        return False
    if folder.name == "analysis" or is_archived(folder):
        return False
    if is_rejected(folder):
        return False
    return True


def run_dirs(root: Path, include_archive: bool = False) -> list:
    """Sorted run directories under `root` that are valid measurements."""
    if include_archive:
        candidates = [f for f in root.glob("*") if f.is_dir() and f.name != "analysis"]
        candidates += [f for f in (root / "_archive").glob("*") if f.is_dir()]
        candidates = [f for f in candidates if not is_rejected(f)]
    else:
        candidates = [f for f in root.glob("*") if is_run(f)]
    return sorted(candidates)


def has_generations(folder: Path) -> bool:
    return (folder / "generations.jsonl").exists()


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1]) / "results" if len(sys.argv) > 1 else Path("results")
    valid = run_dirs(root)
    rejected = [f.name for f in root.glob("*")
                if f.is_dir() and is_rejected(f)]
    print(f"valid runs: {len(valid)}")
    for folder in valid:
        print(f"  {folder.name}")
    if rejected:
        print(f"\nrejected (excluded): {len(rejected)}")
        for name in rejected:
            print(f"  {name}")
