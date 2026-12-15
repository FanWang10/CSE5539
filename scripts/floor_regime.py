"""The floor moves with the cap for one family and not the other — how solid is that, and why?

The verification script found 6.2% for r1-distill-7b at B=256 against 3.4% at B=2048, while
qwen3-4b gives 3.5% at both. That contradicts the "identical floor across regimes" claim I wrote,
so this establishes which of the two figures is trustworthy and whether the difference is real.

Three checks:
  1. The distribution of per-question success counts in each arm, since the floor is mean 2p(1-p)
     and a difference could come from many questions at p=0.5 or from a few.
  2. A bootstrap on each arm's question set, to see whether 3.4 and 6.2 are separable.
  3. The same statistic computed on the 7B's two arms restricted to the SAME questions, which
     removes the item-set difference and leaves only the regime difference.
"""
from __future__ import annotations

import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def load(model, budget):
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        a = m.get("args") or {}
        if (m.get("model") == model and m.get("dataset") == "math500" and m.get("mode") == "sc"
                and a.get("seed") == 7781 and a.get("answer_cap") == 40000
                and a.get("budget") == budget):
            g = defaultdict(list)
            for line in gp.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    g[str(r["id"])].append(bool(r["correct"]))
            if len(g) >= 100:
                return dict(g)
    return {}


def floor(groups):
    return statistics.mean(2 * (sum(v) / len(v)) * (1 - sum(v) / len(v)) for v in groups.values())


def boot(groups, n=2000, seed=0):
    rng = random.Random(seed)
    keys = list(groups)
    out = []
    for _ in range(n):
        pick = [groups[rng.choice(keys)] for _ in keys]
        out.append(statistics.mean(2 * (sum(v) / len(v)) * (1 - sum(v) / len(v)) for v in pick))
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n)]


A = load("r1-distill-7b", 2048)
B = load("r1-distill-7b", 256)
C = load("qwen3-4b", 256)
D = load("qwen3-4b", 2048)

for name, g in (("7B @2048", A), ("7B @256", B), ("4B @256", C), ("4B @2048", D)):
    if not g:
        print(f"{name}: MISSING")
        continue
    counts = Counter(sum(v) for v in g.values())
    lo, hi = boot(g)
    print(f"{name}: n={len(g)}  floor={floor(g):.3f}  95% bootstrap [{lo:.3f}, {hi:.3f}]")
    print(f"    success counts 0..4: " +
          "  ".join(f"{c}:{counts.get(c, 0)}" for c in range(5)))
    p5 = sum(1 for v in g.values() if sum(v) in (1, 2, 3))
    print(f"    questions at p=0.25/0.5/0.75: {p5}")
    print()

# Same questions only: removes the item-set difference.
if A and B:
    shared = sorted(set(A) & set(B))
    Asub = {k: A[k] for k in shared}
    Bsub = {k: B[k] for k in shared}
    print(f"=== the 7B's two arms restricted to the SAME {len(shared)} questions ===")
    print(f"  @2048: {floor(Asub):.3f}   @256: {floor(Bsub):.3f}")
    lo_a, hi_a = boot(Asub)
    lo_b, hi_b = boot(Bsub)
    print(f"  @2048 95% [{lo_a:.3f}, {hi_a:.3f}]   @256 95% [{lo_b:.3f}, {hi_b:.3f}]")
    overlap = not (hi_a < lo_b or hi_b < lo_a)
    print(f"  intervals overlap: {overlap}")
    # Paired: which questions changed stability?
    changed = [(k, sum(A[k]), sum(B[k])) for k in shared
               if (0 < sum(A[k]) < 4) != (0 < sum(B[k]) < 4)]
    print(f"  questions that changed stable<->unstable between the budgets: {len(changed)}")
    for k, a, b in changed[:12]:
        print(f"    id={k:>5}  @2048 {a}/4   @256 {b}/4")
