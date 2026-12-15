#!/usr/bin/env python3
"""Run every check script and report pass / fail / skipped in one table.

Most checks recompute numbers from the per-question records (results/*/generations.jsonl). Those
files are gitignored, so a fresh clone has none, and a check that finds no records often prints
"0 problems" and exits 0. That looks like a pass and is not one. This runner looks for the records
first: when they are missing, record-based checks are reported as SKIPPED, never as passed, and
the run exits non-zero.

    python scripts/run_checks.py               # everything this machine can run
    python scripts/run_checks.py --text-only   # only checks that read .md/.tex/.html (any clone)

Exit code: 0 all run checks passed and none skipped; 1 a check failed; 2 nothing failed but
record-based checks were skipped.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

# Read only documents and committed summaries; safe on any clone.
TEXT = [
    "audit_published", "audit_retraction_framing", "audit_thinkingcap", "audit_thinkingcap_effort",
    "check_checkin", "check_control_chars", "check_floor_claims", "check_job_script", "check_links",
    "check_midtex", "check_sections", "check_slides", "docs_audit",
]
# Need a running llama-server; run by hand.
SERVER = ["check_logprobs", "check_reasoning_logprobs"]
# Rewrites a tracked file (results/contamination_check.json); run by hand.
WRITES = ["contamination_check"]


def all_checks() -> list[str]:
    pats = ("check_*.py", "verify_*.py", "audit_*.py", "*_check.py", "*_audit.py")
    names = {p.stem for pat in pats for p in SCRIPTS.glob(pat)}
    names.discard("run_checks")
    return sorted(names)


def records_present() -> tuple[bool, str]:
    """The final-report runs are the minimum: every final-* and mech-* run must have its records."""
    runs = [d for d in (ROOT / "results").iterdir()
            if d.is_dir() and d.name.startswith(("final-", "mech-")) and (d / "summary.json").exists()]
    missing = [d.name for d in runs if not (d / "generations.jsonl").exists()]
    total = len(list((ROOT / "results").glob("*/generations.jsonl")))
    if not runs:
        return False, "no final-*/mech-* runs under results/"
    if missing:
        return False, f"{len(missing)}/{len(runs)} final/mech runs have no generations.jsonl (e.g. {missing[0]})"
    return True, f"{total} generations.jsonl files; all {len(runs)} final/mech runs present"


def run(name: str) -> tuple[str, int, str]:
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / f"{name}.py")], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    except subprocess.TimeoutExpired:
        return "FAIL", -1, "timed out after 600 s"
    out = p.stdout + p.stderr
    fails = len(re.findall(r"\[FAIL\]", out))
    if p.returncode != 0 or fails:
        last = next((l.strip() for l in reversed(out.splitlines()) if l.strip()), "")
        return "FAIL", fails, f"exit {p.returncode}: {last[:100]}"
    return "ok", 0, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-only", action="store_true", help="run only the document checks")
    args = ap.parse_args()

    have, why = records_present()
    print(f"per-question records: {'yes' if have else 'NO'} ({why})\n")
    rows, failed, skipped = [], 0, 0
    for name in all_checks():
        if name in SERVER or name in WRITES:
            rows.append((name, "manual", "needs a server" if name in SERVER else "writes a tracked file"))
            continue
        if name not in TEXT and (args.text_only or not have):
            rows.append((name, "SKIPPED", "needs results/*/generations.jsonl"))
            skipped += 1
            continue
        status, n, note = run(name)
        failed += status == "FAIL"
        rows.append((name, status, f"{n} [FAIL] lines; {note}" if status == "FAIL" else ""))
    width = max(len(r[0]) for r in rows)
    for name, status, note in rows:
        print(f"  {name:<{width}}  {status:<8} {note}")
    print(f"\n{sum(r[1] == 'ok' for r in rows)} ok, {failed} failed, {skipped} skipped, "
          f"{sum(r[1] == 'manual' for r in rows)} manual")
    if skipped and not failed:
        print("Skipped checks are NOT passes: run them on a machine with the records.")
    return 1 if failed else 2 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
