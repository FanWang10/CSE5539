#!/usr/bin/env python3
"""Collect every headline number from the CURRENT runs, for the docs to quote.

The root docs were written before the n=120 matched-seed sweep and still quote the older mixed-seed,
cap-3000 grid — the same figures that produced three retracted conclusions. Rather than hand-copying
numbers into three documents (where they drift apart), this prints the authoritative set in one
place so the docs can be written from it and re-checked later.

Matched config: seed 7781, answer_cap 40000, single greedy trace unless stated.

    python -u scripts/headline_numbers.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED = 7781
CAP = 40000


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def gather(model=None, dataset=None, mode=None, seed=SEED, cap=CAP):
    arms = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists() or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if model and m.get("model") != model:
            continue
        if dataset and m.get("dataset") != dataset:
            continue
        if mode and m.get("mode") != mode:
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            arms[(m.get("model"), m.get("dataset"), "unbudgeted" if b in (-1, None) else int(b))].append(r)
    return arms


print("=" * 78)
print("HEADLINE NUMBERS — matched seed 7781, answer_cap 40000, single greedy trace")
print("=" * 78)

print("\n## MATH500, single trace, one model family per block\n")
print(f"  {'model':<20}{'budget':>10}{'n':>6}{'accuracy':>10}{'95% interval':>20}"
      f"{'reason/q':>10}{'answer/q':>10}{'total/q':>10}{'ans%':>6}")
rows = gather(dataset="math500")
for key in sorted(rows, key=lambda k: (str(k[0]), k[2] == "unbudgeted", k[2])):
    model, dataset, budget = key
    grp = rows[key]
    if len(grp) < 45:
        continue
    n = len(grp)
    k = sum(bool(r.get("correct")) for r in grp)
    p, lo, hi = wilson(k, n)
    reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in grp)
    answer = statistics.mean(r.get("content_tokens") or 0 for r in grp)
    total = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
    print(f"  {model:<20}{str(budget):>10}{n:>6}{p:>10.1%}   [{lo:>5.1%}, {hi:>5.1%}]"
          f"{reason:>10,.0f}{answer:>10,.0f}{total:>10,.0f}{answer / total if total else 0:>6.0%}")

print("\n## AIME combined (2024 + 2022-23), single trace\n")
print(f"  {'model':<20}{'budget':>10}{'n':>6}{'accuracy':>10}{'95% interval':>20}"
      f"{'reason/q':>10}{'answer/q':>10}{'total/q':>10}{'ans%':>6}")
rows = gather(dataset="aime_combined", seed=None)
for key in sorted(rows, key=lambda k: (str(k[0]), k[2] == "unbudgeted", k[2])):
    model, dataset, budget = key
    grp = rows[key]
    if len(grp) < 90:
        continue
    n = len(grp)
    k = sum(bool(r.get("correct")) for r in grp)
    p, lo, hi = wilson(k, n)
    reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in grp)
    answer = statistics.mean(r.get("content_tokens") or 0 for r in grp)
    total = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
    print(f"  {model:<20}{str(budget):>10}{n:>6}{p:>10.1%}   [{lo:>5.1%}, {hi:>5.1%}]"
          f"{reason:>10,.0f}{answer:>10,.0f}{total:>10,.0f}{answer / total if total else 0:>6.0%}")

print("\n## The cost claim: reasoning-token accounting vs total-token accounting\n")
for model, dataset, seed, cap in (("r1-distill-7b", "math500", SEED, CAP),
                                  ("r1-distill-7b-q6k", "math500", SEED, CAP),
                                  ("qwen3-4b", "math500", SEED, CAP),
                                  ("r1-distill-7b", "aime_combined", None, CAP)):
    arms = gather(model=model, dataset=dataset, seed=seed, cap=cap)
    base = arms.get((model, dataset, "unbudgeted"))
    if not base:
        continue
    br = statistics.mean(r.get("reasoning_tokens") or 0 for r in base)
    bt = statistics.mean(r.get("completion_tokens") or 0 for r in base)
    print(f"  {model} / {dataset}")
    for key in sorted((k for k in arms if k[2] != "unbudgeted"), key=lambda k: k[2]):
        grp = arms[key]
        if len(grp) < 45:
            continue
        rr = statistics.mean(r.get("reasoning_tokens") or 0 for r in grp)
        tt = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
        claimed = 1 - rr / br if br else 0
        real = 1 - tt / bt if bt else 0
        ratio = claimed / real if real else float("inf")
        print(f"    B={key[2]:<6} reasoning-based {claimed:>6.0%}  total-based {real:>6.0%}"
              f"  overstates {ratio:>4.1f}x")

print("\n## Relative reduction and cost ratio vs unbudgeted (the 'is it free' claim)\n")
for model, dataset in (("r1-distill-7b", "math500"), ("r1-distill-7b-q6k", "math500"),
                       ("qwen3-4b", "math500")):
    arms = gather(model=model, dataset=dataset, seed=SEED, cap=CAP)
    base = arms.get((model, dataset, "unbudgeted"))
    if not base:
        continue
    bacc = sum(bool(r.get("correct")) for r in base) / len(base)
    btok = statistics.mean(r.get("completion_tokens") or 0 for r in base)
    best = None
    for key in sorted((k for k in arms if k[2] != "unbudgeted"), key=lambda k: k[2]):
        grp = arms[key]
        if len(grp) < 45:
            continue
        acc = sum(bool(r.get("correct")) for r in grp) / len(grp)
        tok = statistics.mean(r.get("completion_tokens") or 0 for r in grp)
        if best is None or (tok < best[2] and acc >= bacc - 0.03):
            best = (key[2], acc, tok)
    if best:
        print(f"  {model}: unbudgeted {bacc:.1%} at {btok:,.0f} tok/q  ->  "
              f"B={best[0]} {best[1]:.1%} at {best[2]:,.0f} tok/q  "
              f"({(best[2] / btok - 1) * 100:+.0f}% tokens, {(best[1] - bacc) * 100:+.1f} points)")

print("\n" + "=" * 78)
print("Every figure above is from runs with seed 7781 and answer_cap 40000 (AIME: cap 40000,")
print("seed not fixed), so they are mutually comparable. The older mixed-seed cap-3000 grid is")
print("NOT comparable and produced three retracted conclusions - see HEADROOM_CORRECTION.md.")
print("=" * 78)
