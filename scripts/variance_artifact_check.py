"""Is the length-variance signal real signal, or an artifact of the context ceiling?

variance_signal.py found that thinking-length variance predicts unsolved questions on the 7B
(AUC 0.913, permutation p = 0.001) but NOT on the 1.5B (p = 0.27). That asymmetry needs
explaining before the result can be trusted.

The suspicion: hard questions in the 7B run may run into the 16,384-token context ceiling. If
several traces of the same question are all truncated, their lengths cluster near the ceiling,
which DEFLATES the variance. That would make variance an inverted proxy for "hit the limit"
rather than for difficulty, and would explain why the by-level CV decreases with difficulty
(L1 0.247 down to L5 0.076) - the opposite of the naive expectation.

This script checks that directly: reasoning-length distributions by level, and how often traces
land near the ceiling.

    python -u scripts/variance_artifact_check.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

CEILING = 16384
NEAR = 0.8  # "near the ceiling" as a fraction


def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def main():
    for model in ("r1-distill-7b", "r1-distill-1.5b"):
        rows = []
        for folder in run_index.run_dirs(ROOT / "results"):
            meta_path = folder / "metadata.json"
            if not meta_path.exists():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("model") != model or meta.get("dataset") != "math500":
                continue
            if meta.get("mode") != "sc":
                continue
            path = folder / "generations.jsonl"
            if path.exists():
                rows.extend(read_jsonl(path))
        if not rows:
            continue

        print(f"\n=== {model}: self-consistency traces, is the context ceiling involved? ===")
        by_level = {}
        for r in rows:
            by_level.setdefault(r.get("level"), []).append(r)

        print(f"  {'level':>6}{'n':>5}{'mean len':>10}{'max len':>10}{'near ceiling':>14}")
        for level in sorted(by_level, key=lambda x: (x is None, x)):
            sub = by_level[level]
            lens = [r.get("reasoning_tokens") or 0 for r in sub]
            near = sum(1 for v in lens if v >= CEILING * NEAR)
            print(f"  {str(level):>6}{len(sub):>5}{statistics.mean(lens):>10,.0f}"
                  f"{max(lens):>10,}{near:>8}/{len(sub)}")

        # Per-question: does a question whose traces all sit near the ceiling show low variance?
        by_q = {}
        for r in rows:
            by_q.setdefault(str(r.get("id")), []).append(r)
        low_cv_near, high_cv_near, low_cv_far, high_cv_far = 0, 0, 0, 0
        for q, group in by_q.items():
            lens = [r.get("reasoning_tokens") or 0 for r in group]
            if len(lens) < 2 or statistics.mean(lens) <= 0:
                continue
            cv = statistics.pstdev(lens) / statistics.mean(lens)
            near = statistics.mean(lens) >= CEILING * NEAR
            if near:
                low_cv_near += cv < 0.1
                high_cv_near += cv >= 0.1
            else:
                low_cv_far += cv < 0.1
                high_cv_far += cv >= 0.1
        print(f"\n  questions whose MEAN trace length is >= {NEAR:.0%} of the ceiling:")
        print(f"    with LOW variance (<0.1 CV) : {low_cv_near}")
        print(f"    with high variance          : {high_cv_near}")
        print(f"  questions well below the ceiling:")
        print(f"    with LOW variance (<0.1 CV) : {low_cv_far}")
        print(f"    with high variance          : {high_cv_far}")

        if low_cv_near > 0 and high_cv_near == 0:
            print(f"\n  -> ARTIFACT LIKELY. Every question running near the ceiling shows low")
            print(f"     variance, because all its traces cluster at the limit. Low variance")
            print(f"     therefore means 'hit the cap', not 'confidently solved'.")
        elif low_cv_near + high_cv_near == 0:
            print(f"\n  -> No question runs near the ceiling, so truncation cannot explain")
            print(f"     the variance result.")
        else:
            print(f"\n  -> Mixed: truncation affects only some questions, so it explains part")
            print(f"     of the pattern at most.")


if __name__ == "__main__":
    main()
