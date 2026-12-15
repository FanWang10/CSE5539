"""Archive small smoke-test runs so the headline analysis only uses real samples.

Mixing n=4 smoke runs with n=30 runs makes a Pareto curve meaningless. Runs below a
question threshold get moved to results/_archive/ and are excluded from the default
analysis; pass --include-smoke to analyze.py to bring them back.

    python -u scripts/clean_results.py --dry-run
    python -u scripts/clean_results.py
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ARCHIVE = RESULTS / "_archive"


def question_count(folder: Path):
    """Question count from generations.jsonl, ignoring per-trace duplicates."""
    path = folder / "generations.jsonl"
    if not path.exists():
        return None, 0
    ids, traces = set(), 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("id") is not None:
            ids.add(str(row["id"]))
        if row.get("phase") in (None, "probe", "adaptive"):
            traces += 1
    return len(ids), traces


def is_rejected(folder: Path):
    """A run explicitly marked as an invalid measurement.

    The first alloc-only attempt is the case: its probe budget (4096) sat above every
    allocation, so no rollout was ever reused and the arm measured a fixed ~4096-token
    generate rather than allocation. It produced a plausible 83.3% at 4,430 tok/query and
    would be read as a real arm by anyone scanning the analysis. Such runs are archived so
    they cannot be cited, while their metadata is kept as a record.
    """
    marker = folder / "REJECTED.md"
    return marker.exists()


def is_active(folder: Path, quiet_minutes: float = 15.0):
    """A run still being written to must never be archived.

    An in-flight run has few completed questions by construction, so a bare question-count
    threshold would move it out from under the running experiment. Presence of recent
    generation writes is the signal that actually distinguishes in-progress from abandoned.
    """
    path = folder / "generations.jsonl"
    if not path.exists():
        return False
    age = (datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)).total_seconds() / 60
    return age < quiet_minutes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-questions", type=int, default=15)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    ARCHIVE.mkdir(parents=True, exist_ok=True)
    moved = kept = 0

    for folder in sorted(RESULTS.iterdir()):
        if not folder.is_dir() or folder.name in ("analysis", "_archive"):
            continue
        questions, traces = question_count(folder)
        if questions is None:
            continue
        rejected = is_rejected(folder)
        active = is_active(folder)
        if active and not rejected:
            print(f"  skip     {folder.name}  (ACTIVE, {questions} questions so far)")
            continue
        if rejected or questions < args.min_questions:
            reason = "REJECTED" if rejected else f"n={questions}"
            dest = ARCHIVE / folder.name
            print(f"  archive  {folder.name}  ({reason}, {traces} generations)")
            if not args.dry_run:
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.move(str(folder), str(dest))
            moved += 1
        else:
            print(f"  keep     {folder.name}  (n={questions}, {traces} generations)")
            kept += 1

    verb = "would move" if args.dry_run else "moved"
    print(f"\n{verb} {moved} run(s) to results/_archive/, kept {kept}")


if __name__ == "__main__":
    main()
