#!/usr/bin/env python3
"""Current results at a glance, small models first.

Written for the "validate on small models before spending big ones" loop: the local 7B and 4B are
free to iterate on, the 5090's 32B is not, so the order of operations is to establish a method's
behaviour locally and only then commit remote time to it.

Reads only runs with a summary.json, so nothing partial is reported as a result.

    python -u scripts/current_results.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def rows_of(fragment, require_summary=True, seed=7781, cap=40000, strict=True):
    """Runs matching the MATCHED configuration by default.

    The older mixed-seed cap-3000 grid is not comparable - it produced three retracted
    conclusions - so including it in a 'current results' report invites exactly the cross-regime
    comparison this project keeps catching. Pass strict=False to see it.
    """
    out = []
    for folder in run_index.run_dirs(ROOT / "results"):
        if fragment not in folder.name:
            continue
        if require_summary and not (folder / "summary.json").exists():
            continue
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        am = meta.get("args") or {}
        if strict:
            if seed is not None and am.get("seed") != seed:
                continue
            if cap is not None and am.get("answer_cap") != cap:
                continue
        recs = [json.loads(l) for l in (folder / "generations.jsonl").read_text(
            encoding="utf-8").splitlines() if l.strip()]
        out.append((folder.name, meta, recs))
    return sorted(out, key=lambda x: x[0])


def table(title, fragment, key=lambda r: r.get("budget")):
    print(f"\n=== {title} ===")
    runs = rows_of(fragment)
    if not runs:
        print("  (nothing complete)")
        return
    for name, meta, recs in runs:
        a = meta.get("args") or {}
        by = {}
        for r in recs:
            if r.get("phase") in ("probe", "adaptive"):
                continue
            by.setdefault(key(r), []).append(r)
        print(f"  {name}")
        print(f"    model={meta.get('model')} dataset={meta.get('dataset')} "
              f"mode={meta.get('mode')} seed={a.get('seed')} cap={a.get('answer_cap')} "
              f"temp={a.get('temperature')}")
        sampled = (meta.get("mode") == "sc") or ((a.get("samples") or 1) > 1)
        if sampled:
            print("    NOTE multi-sample arm: n below is TRACES, not questions, so 'acc' is the")
            print("    per-trace rate. The majority-vote accuracy is what summary.json reports and")
            print("    is HIGHER; correct is a per-trace flag, verified in noise_floor.py.")
        print(f"    {'arm':>10}{'n':>6}{'acc':>8}{'95% interval':>20}{'total/q':>10}")
        for b in sorted(by, key=lambda x: (x is None, str(x))):
            grp = by[b]
            n = len(grp)
            k = sum(bool(r.get("correct")) for r in grp)
            p, lo, hi = wilson(k, n)
            tok = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
            print(f"    {str(b):>10}{n:>6}{p:>8.1%}   [{lo:>5.1%}, {hi:>5.1%}]{tok:>10,.0f}")


print("=" * 78)
print("CURRENT RESULTS — small and local first, then the remote 32B")
print("=" * 78)

table("LOCAL 7B — MATH500, matched seed 7781 / cap 40000 (the reference grid)",
      "r1-distill-7b_math500")
table("LOCAL Qwen3-4B — MATH500, matched seed 7781 / cap 40000",
      "qwen3-4b_math500")
table("LOCAL 7B — AIME combined, cap 40000", "r1-distill-7b_aime_combined")
table("LOCAL Qwen3-4B — AIME combined, cap 40000", "qwen3-4b_aime_combined")
table("REMOTE 32B — QwQ-32B, MATH500", "qwq-32b_math500")

print("\n" + "=" * 78)
print("reading: intervals that overlap mean the budget is not resolvably changing accuracy.")
print("A row whose 'total/q' is far below its 'budget' is the relocation effect: the thinking")
print("cap bit but the answer channel did not.")
print("=" * 78)
