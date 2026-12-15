#!/usr/bin/env python3
"""Apply a grader fix to stored records, without folding in anything else.

Written for the 2026-11-24 degree fix (grading.normalize now strips ^\\circ etc.). A record's
``correct`` is changed only when BOTH hold:

* the current grader disagrees with the stored value, and
* a degree mark appears in the prediction or the gold answer, so the fix explains the change.

Any other disagreement is counted and listed as drift (an older grader change, or a record
written by a different path) and left alone. A changed record keeps its old value in
``correct_before_regrade`` and names the fix in ``regraded``, so the change is reversible and
idempotent: a second run finds nothing to do.

``summary.json`` is rebuilt only when ``run_experiment.summarize`` over the stored records, with
the OLD grades, reproduces the stored ``overall`` block exactly. Otherwise (self-consistency and
adaptive summaries are built from per-question records that are not on disk) it is left as is
and listed, and the analysis scripts that read records directly are the source of truth.

    python scripts/regrade.py            # dry run: report only
    python scripts/regrade.py --write    # apply
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grading  # noqa: E402
from run_experiment import DATASETS, summarize  # noqa: E402

FIX = "2026-11-24 degree marks stripped (grading.normalize)"
DEGREE = re.compile(r"\\circ|\u00b0|\\degree|degree")


def grade_as(record: dict) -> str:
    return DATASETS.get(record.get("dataset") or "math500", {}).get("grade_as", "math")


def explained(record: dict) -> bool:
    text = f"{record.get('prediction') or ''} {record.get('gold') or ''}"
    return bool(DEGREE.search(text))


def same(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(a - b) < 1e-9
    return a == b


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()

    files = sorted(p for p in (ROOT / "results").rglob("*.jsonl") if "_archive" not in p.parts)
    changed_total, drift, rebuilt, kept = 0, [], [], []
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        records, changed = [], 0
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                records.append(line)
                continue
            if not isinstance(record, dict) or "correct" not in record or record.get("error"):
                records.append(record)
                continue
            new = grading.grade(record.get("prediction"), record.get("gold"), grade_as(record))
            if bool(new) != bool(record["correct"]):
                if explained(record):
                    record["correct_before_regrade"] = record["correct"]
                    record["correct"] = bool(new)
                    record["regraded"] = FIX
                    changed += 1
                else:
                    drift.append((path.relative_to(ROOT), record.get("id") or record.get("unique_id"),
                                  record.get("prediction"), record.get("gold"), record["correct"]))
            records.append(record)
        changed_total += changed
        if not changed:
            continue
        print(f"{changed:4d}  {path.relative_to(ROOT)}")

        summary_path = path.parent / "summary.json"
        new_summary = None
        if path.name == "generations.jsonl" and summary_path.exists():
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            dicts = [r for r in records if isinstance(r, dict)]
            old_view = [dict(r, correct=r.get("correct_before_regrade", r.get("correct"))) for r in dicts]
            if "overall" in summary and same(summarize(old_view), summary["overall"]):
                summary["overall"] = summarize(dicts)
                summary["regraded"] = FIX
                new_summary = summary
                rebuilt.append(summary_path.relative_to(ROOT))
            else:
                kept.append(summary_path.relative_to(ROOT))

        if args.write:
            # Keep each file's own line endings: cluster files are LF, local ones CRLF, and
            # write_text on Windows would turn every LF file into a whole-file diff.
            eol = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            path.write_bytes("".join(
                (r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)) + eol
                for r in records).encode("utf-8"))
            if new_summary is not None:
                eol = "\r\n" if b"\r\n" in summary_path.read_bytes() else "\n"
                text = json.dumps(new_summary, indent=2) + "\n"
                summary_path.write_bytes(text.replace("\n", eol).encode("utf-8"))

    print(f"\nrecords changed: {changed_total}  ({'written' if args.write else 'dry run'})")
    print(f"summaries rebuilt: {len(rebuilt)}   left unchanged (not reproducible): {len(kept)}")
    for p in kept:
        print(f"  kept  {p}")
    print(f"drift (grader disagrees, not degree-related, left alone): {len(drift)}")
    for item in drift[:30]:
        print("  ", *item)


if __name__ == "__main__":
    main()
