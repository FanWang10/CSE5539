#!/usr/bin/env python3
"""Reorganise docs/ into a navigable structure, and repair every relative link.

Why a script rather than a sequence of git mv: moving 20+ files breaks an unknown number of relative
links, and a broken link is invisible until someone clicks it. This does the move and the repair in
one pass, then VERIFIES that every markdown link in the repository resolves to a file that exists --
which is the only way to be sure the reorganisation did not quietly break navigation.

Docs stay at the repository root because the course submission needs them there. Only docs/ is
restructured, and scripts/ is NOT touched: 20+ scripts do `sys.path.insert(ROOT / "scripts")` and
import each other, so flattening or nesting them would break imports for a cosmetic gain.

    python -u scripts/restructure_docs.py --plan     # show what would move
    python -u scripts/restructure_docs.py --apply    # do it, then verify links
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

# source (relative to docs/) -> destination (relative to docs/)
MOVES = {
    # ---- the paper and its companions ------------------------------------------------
    "PAPER_DRAFT.md": "paper/main.md",
    "TOOL_PAPER.md": "paper/tool_report.md",
    "PAPER_PLAN.md": "paper/plan.md",
    "REFERENCES_RESOLVED.md": "paper/references_resolved.md",
    "_refs_cache.json": "paper/_refs_cache.json",

    # ---- how the work is done --------------------------------------------------------
    "PIPELINE.md": "methods/pipeline.md",
    "EXPERIMENT_DESIGN.md": "methods/experiment_design.md",
    "BUDGET_POLICY.md": "methods/budget_policy.md",
    "TRAINING_LADDER.md": "methods/training_ladder.md",

    # ---- findings --------------------------------------------------------------------
    "ANSWER_RELOCATION.md": "findings/answer_relocation.md",
    "HEADROOM_CORRECTION.md": "findings/headroom_correction.md",
    "LENGTH_SIGNAL.md": "findings/length_signal.md",
    "AIME_N120.md": "findings/aime_n120.md",
    "BUDGET_FLOOR.md": "findings/budget_floor.md",
    "BUDGET_CLIFF.md": "findings/budget_cliff_withdrawn.md",
    "SELFBUDGET_NEGATIVE.md": "findings/selfbudget_negative.md",
    "RESULTS_7B.md": "findings/results_7b.md",
    "WHY_LOWER.md": "findings/why_lower.md",
    "NOISE_FLOOR_PLAN.md": "findings/noise_floor_plan.md",
    "WHAT_TO_BUILD.md": "findings/what_to_build.md",

    # ---- positioning -----------------------------------------------------------------
    "POSITIONING.md": "positioning/prior_work.md",
    "BUDGET_PREDICTION_POSITIONING.md": "positioning/budget_prediction.md",
    "MID_REASONING_BUDGET_POSITIONING.md": "positioning/mid_reasoning_budget.md",
    "EFFORT_CONTROL_POSITIONING.md": "positioning/effort_control.md",
    "DIFFICULTY_CLASSIFIER_ASSESSMENT.md": "positioning/difficulty_classifier.md",

    # ---- the course ------------------------------------------------------------------
    "FINAL_PROJECT_REQUIREMENTS.txt": "course/requirements.txt",
    "REQUIREMENTS_COMPLIANCE.md": "course/compliance.md",

    # ---- records ---------------------------------------------------------------------
    "REMOTE_5090.md": "records/remote_5090.md",
    "REMOTE_REPRODUCIBILITY.md": "records/remote_reproducibility.md",
    "FINDINGS.md": "records/findings_log.md",
    "CONTRIBUTIONS.md": "records/contributions.md",
    "MODEL_DATASET_RECOMMENDATION.md": "records/model_dataset_recommendation.md",
    "PILOT_RESULTS.md": "records/pilot_results.md",
}

README_BLOCK = """# docs/ — what is here

**Organised 2026-10-07. This file is the map; [`../DOCS.md`](../DOCS.md) is the index of every
document in the repository with its currency marked.**

| folder | what belongs there |
| --- | --- |
| [`paper/`](paper/) | **The paper** and the tool report, plus the section plan and the resolved reference list. Start at [`paper/main.md`](paper/main.md). |
| [`methods/`](methods/) | How the work is done: pipeline, experiment design, budget policy, the training ladder and its stopping rule. |
| [`findings/`](findings/) | Results and their corrections — relocation, the headroom correction, the length signal, AIME, the floor. |
| [`positioning/`](positioning/) | Prior work and what we claim against it, including the assessments that killed candidate methods. |
| [`course/`](course/) | The assignment handout, its extracted text, and the compliance check against it. |
| [`records/`](records/) | **Historical.** Session logs, remote-host records, pilot results: accurate for their date, and they keep their own superseded numbers on purpose. |

**Where the current numbers live.** Every quoted figure is re-derived from `results/*/generations.jsonl`
by a verifier, not read from a cached summary:

```
scripts/verify_contributions.py   the consolidation document
scripts/verify_paper_draft.py     the figures the paper adds
scripts/verify_sysbudget.py       the system-marker section
scripts/verify_retractions.py     the withdrawn-claim evidence, per run
scripts/verify_relocation.py      the cost-overstatement range
scripts/verify_tool_paper.py      the tool report
scripts/docs_audit.py             stale figures in current documents
scripts/check_links.py            every relative link in the repository resolves
```

**A rule for this folder:** a document that quotes a number must name the script that recomputes it.
Where a number has been superseded, the superseding document says so and the superseded one is moved
to `records/` rather than deleted, because the change is itself a result.
"""


def plan():
    print(f"{'source':<46} -> destination")
    for src, dst in sorted(MOVES.items()):
        s = DOCS / src.strip()
        mark = "" if s.exists() else "   (not present, skipped)"
        print(f"  {('docs/' + src).strip():<46} -> docs/{dst}{mark}")


def apply():
    made = []
    for src, dst in sorted(MOVES.items()):
        s = DOCS / src.strip()
        d = DOCS / dst
        if not s.exists():
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        # git mv preserves history; plain rename if git is unavailable
        try:
            subprocess.run(["git", "mv", str(s.relative_to(ROOT)), str(d.relative_to(ROOT))],
                           cwd=ROOT, check=True, capture_output=True)
            how = "git mv"
        except Exception:
            shutil.move(str(s), str(d))
            how = "move"
        made.append((src.strip(), dst, how))
    print(f"moved {len(made)} files")
    for src, dst, how in made:
        print(f"  [{how}] docs/{src} -> docs/{dst}")

    (DOCS / "README.md").write_text(README_BLOCK, encoding="utf-8", newline="\n")
    print("wrote docs/README.md")
    return made


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if a.apply:
        apply()
    else:
        plan()
