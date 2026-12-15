#!/usr/bin/env python3
"""Does the headline operating point survive a different seed?

THE CLAIM UNDER TEST. The paper's headline is R1-Distill-7B at B=256: 85.8% at 1,914 tokens against 85.8%
unbudgeted at 3,378 — a 43% token saving at no measurable accuracy cost. That rests on ONE seed (7781).

A seed replication answers a narrower question than "is it true": it asks whether the measured difference
between a budget and its own unbudgeted reference is stable, or whether it moved by more than the
between-run spread this project already measured (1.7-3.3 points on 120 questions). If the saving and the
accuracy difference both reproduce, the claim is a property of the setting. If either moves, the claim is a
property of the seed and must be reported as such.

Each seed's saving is computed AGAINST ITS OWN unbudgeted arm, never across seeds — otherwise the seed
effect would be counted as a budget effect.

    python -u scripts/seed_variance.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def load(model="r1-distill-7b", dataset="math500", cap=40000):
    """{seed: {"unbudgeted": info, budget: info, ...}} from llama.cpp arms only."""
    out = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        if cap is not None and a.get("answer_cap") != cap:
            continue
        # T=0.6 ONLY. Without this the temperature sweep overwrote seed 7781's B=256 with the T=0.9 arm
        # (86.7% / 2,012 tokens instead of the published 83.3% / 1,914), because the loader keys on
        # (seed, budget) and assigns whichever matching folder it reaches last. That would have silently
        # changed a number this script exists to check. Same hazard as the verifiers' selectors.
        if a.get("temperature") != 0.6:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not rows:
            continue

        def stats(subset):
            return dict(
                n=len(subset),
                acc=sum(1 for r in subset if r.get("correct")) / len(subset),
                total=statistics.mean(r.get("completion_tokens") or 0 for r in subset),
                reasoning=statistics.mean(r.get("reasoning_tokens") or 0 for r in subset),
                answer=statistics.mean(r.get("content_tokens") or 0 for r in subset),
            )

        seed = a.get("seed")
        out.setdefault(seed, {})
        if m.get("mode") == "greedy":
            out[seed]["unbudgeted"] = {**stats(rows), "folder": folder.name}
            continue

        # A FIXED RUN HOLDS ONE ARM PER BUDGET in the same file, so the rows have to be split by their
        # own `budget` field. The first version aggregated all 360 rows once and assigned that single
        # figure to every budget key -- which made B=128, B=256 and B=512 appear byte-identical
        # (84.7% / 2,116 tokens each) and would have reported a flat curve that does not exist.
        by_budget = {}
        for r in rows:
            b = r.get("budget")
            if b is None:
                continue
            by_budget.setdefault(int(b), []).append(r)
        for b, subset in by_budget.items():
            if len(subset) >= 20:
                out[seed][b] = {**stats(subset), "folder": folder.name}
    return out


data = load()

print("=" * 100)
print("SEED REPLICATION — R1-Distill-7B / MATH500 / n=120 / T=0.6 / cap 40000")
print("=" * 100)

seeds = sorted(k for k in data if k is not None)
print(f"\n  seeds present: {seeds}")

print(f"\n  {'seed':>6}{'arm':>12}{'n':>5}{'acc':>8}{'total':>8}{'reason':>8}{'answer':>8}")
for s in seeds:
    for key in ("unbudgeted", 128, 256, 512):
        if key not in data[s]:
            continue
        v = data[s][key]
        lbl = "unbudgeted" if key == "unbudgeted" else f"B={key}"
        print(f"  {s:>6}{lbl:>12}{v['n']:>5}{v['acc']:>7.1%}{v['total']:>8,.0f}"
              f"{v['reasoning']:>8,.0f}{v['answer']:>8,.0f}")

# ---- within-seed saving and accuracy difference ------------------------------------------------
print(f"\n{'=' * 100}")
print("WITHIN-SEED COMPARISON — each budget against ITS OWN unbudgeted arm")
print("=" * 100)

per_seed = {}
for s in seeds:
    if "unbudgeted" not in data[s]:
        continue
    base = data[s]["unbudgeted"]
    per_seed[s] = {}
    for key in (128, 256, 512):
        if key not in data[s]:
            continue
        v = data[s][key]
        per_seed[s][key] = dict(
            d_acc=v["acc"] - base["acc"],
            saving=1 - v["total"] / base["total"],
            base_acc=base["acc"], acc=v["acc"],
        )

if not per_seed:
    print("\n  no seed has BOTH a budgeted and an unbudgeted arm yet.")
    print("  The saving must be computed within a seed, so the replication is incomplete until the")
    print("  unbudgeted arm for each new seed finishes.")
else:
    for b in (128, 256, 512):
        rows = [(s, per_seed[s][b]) for s in sorted(per_seed) if b in per_seed[s]]
        if not rows:
            continue
        print(f"\n  B={b}")
        print(f"    {'seed':>6}{'base acc':>10}{'acc':>8}{'d_acc':>9}{'saving':>9}")
        for s, r in rows:
            # d_acc is a FRACTION; the column header says points. The first version printed
            # {r['d_acc']:>+8.1f} directly, so a real -0.8-point difference appeared as "-0.0" and the
            # replication's most important number was invisible in the very table built to show it.
            print(f"    {s:>6}{r['base_acc']:>9.1%}{r['acc']:>8.1%}{r['d_acc'] * 100:>+8.1f}"
                  f"{r['saving']:>8.1%}")
        if len(rows) >= 2:
            ds = [r["d_acc"] * 100 for _, r in rows]
            sv = [r["saving"] for _, r in rows]
            print(f"    spread across seeds: d_acc {max(ds) - min(ds):.1f} points, "
                  f"saving {(max(sv) - min(sv)) * 100:.1f} points")

print(f"\n{'=' * 100}")
print("""HOW TO READ THIS

  The between-run spread this project already measured is 1.7-3.3 points at n=120. A difference in
  d_acc across seeds LARGER than that means the seed changes the conclusion; smaller means the
  conclusion is a property of the setting and the seed is noise.

  A saving that moves by more than a couple of points is the more serious finding of the two: it would
  mean the headline "43% for free" is a specific draw rather than a stable exchange rate.""")
print("=" * 100)
