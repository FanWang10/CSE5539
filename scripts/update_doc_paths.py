#!/usr/bin/env python3
"""Update the doc paths that scripts and DOCS.md refer to after the docs/ reorganisation.

The reorganisation moved 33 documents. Markdown links were repaired separately (fix_links.py); this
handles the two other places a path appears and neither is a markdown link:

  1. **scripts/*.py string literals** -- `docs/WHAT_TO_BUILD.md` inside a docstring or a comparison
     list. These matter: `docs_audit.py` and `build_references.py` open files by these paths, so a
     stale one silently degrades a check into a no-op.
  2. **DOCS.md prose and table cells** -- the link TARGET was repaired by fix_links.py, but the
     DISPLAYED text still says the old uppercase name, which is cosmetic yet misleading.

Ordered longest-first so `docs/ANSWER_RELOCATION.md` is not partially rewritten by a shorter prefix.

    python -u scripts/update_doc_paths.py --plan
    python -u scripts/update_doc_paths.py --apply
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# old path suffix -> new, longest first
RENAMES = [
    ("docs/FINAL_PROJECT_REQUIREMENTS.txt", "docs/course/requirements.txt"),
    ("docs/REQUIREMENTS_COMPLIANCE.md", "docs/course/compliance.md"),
    ("docs/PAPER_DRAFT.md", "docs/paper/main.md"),
    ("docs/TOOL_PAPER.md", "docs/paper/tool_report.md"),
    ("docs/PAPER_PLAN.md", "docs/paper/plan.md"),
    ("docs/REFERENCES_RESOLVED.md", "docs/paper/references_resolved.md"),
    ("docs/PIPELINE.md", "docs/methods/pipeline.md"),
    ("docs/EXPERIMENT_DESIGN.md", "docs/methods/experiment_design.md"),
    ("docs/BUDGET_POLICY.md", "docs/methods/budget_policy.md"),
    ("docs/TRAINING_LADDER.md", "docs/methods/training_ladder.md"),
    ("docs/ANSWER_RELOCATION.md", "docs/findings/answer_relocation.md"),
    ("docs/HEADROOM_CORRECTION.md", "docs/findings/headroom_correction.md"),
    ("docs/LENGTH_SIGNAL.md", "docs/findings/length_signal.md"),
    ("docs/AIME_N120.md", "docs/findings/aime_n120.md"),
    ("docs/BUDGET_FLOOR.md", "docs/findings/budget_floor.md"),
    ("docs/BUDGET_CLIFF.md", "docs/findings/budget_cliff_withdrawn.md"),
    ("docs/SELFBUDGET_NEGATIVE.md", "docs/findings/selfbudget_negative.md"),
    ("docs/RESULTS_7B.md", "docs/findings/results_7b.md"),
    ("docs/WHY_LOWER.md", "docs/findings/why_lower.md"),
    ("docs/NOISE_FLOOR_PLAN.md", "docs/findings/noise_floor_plan.md"),
    ("docs/WHAT_TO_BUILD.md", "docs/findings/what_to_build.md"),
    ("docs/POSITIONING.md", "docs/positioning/prior_work.md"),
    ("docs/BUDGET_PREDICTION_POSITIONING.md", "docs/positioning/budget_prediction.md"),
    ("docs/MID_REASONING_BUDGET_POSITIONING.md", "docs/positioning/mid_reasoning_budget.md"),
    ("docs/EFFORT_CONTROL_POSITIONING.md", "docs/positioning/effort_control.md"),
    ("docs/DIFFICULTY_CLASSIFIER_ASSESSMENT.md", "docs/positioning/difficulty_classifier.md"),
    ("docs/REMOTE_REPRODUCIBILITY.md", "docs/records/remote_reproducibility.md"),
    ("docs/REMOTE_5090.md", "docs/records/remote_5090.md"),
    ("docs/MODEL_DATASET_RECOMMENDATION.md", "docs/records/model_dataset_recommendation.md"),
    ("docs/PILOT_RESULTS.md", "docs/records/pilot_results.md"),
    ("docs/FINDINGS.md", "docs/records/findings_log.md"),
    ("docs/CONTRIBUTIONS.md", "docs/records/contributions.md"),
    ("docs/_refs_cache.json", "docs/paper/_refs_cache.json"),
]


def targets():
    out = list((ROOT / "scripts").glob("*.py"))
    out += [ROOT / f for f in ("DOCS.md", "README.md", "TASKS.md", "PROGRESS.md", "HANDOFF.md",
                               "PLAN.md", "Baseline_Dataset.md") if (ROOT / f).exists()]
    return out


def main(apply: bool):
    total = 0
    for p in targets():
        if p.name in ("update_doc_paths.py",):
            continue
        text = p.read_text(encoding="utf-8")
        new = text
        hits = []
        for old, dst in RENAMES:
            if old in new:
                n = new.count(old)
                hits.append((old, dst, n))
                new = new.replace(old, dst)
        if hits:
            total += len(hits)
            print(f"{p.relative_to(ROOT)}")
            for old, dst, n in hits:
                print(f"    {n}x  {old}  ->  {dst}")
            if apply:
                p.write_text(new, encoding="utf-8", newline="\n")
    print(f"\n{'updated' if apply else 'would update'} {total} path references")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    raise SystemExit(main(a.apply))
