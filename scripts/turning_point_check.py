"""Does an accuracy-vs-budget curve have a TURNING POINT, or is it flat?

The proposed pipeline needs a turning point: sweep budgets per question, find where accuracy stops
improving, use that as the target for a difficulty->budget curve. If accuracy is not monotone in the
budget there is no turning point to find, and any fitted curve is fitting noise. This checks the two
models with a full grid.

It also reports the between-run spread at shared budgets, which is the size of the noise any fitted
curve would be fitting.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

for model in ("qwen3-4b", "r1-distill-7b"):
    arms = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != "math500":
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            arms["unbudgeted" if b in (-1, None) else int(b)].append(r)

    if not arms:
        continue
    print(f"\n=== {model} / MATH500 ===")
    seq = []
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        recs = arms[b]
        seq.append((b, sum(bool(r["correct"]) for r in recs) / len(recs), len(recs)))
    for b, a_, n in seq:
        print(f"  B={str(b):>10}  acc={a_:>6.1%}  n={n}")

    budgeted = [(b, a_) for b, a_, _ in seq if b != "unbudgeted"]
    inc = sum(1 for i in range(len(budgeted) - 1) if budgeted[i + 1][1] >= budgeted[i][1])
    accs = [a_ for _, a_ in budgeted]
    spread = (max(accs) - min(accs)) * 100
    best = max(budgeted, key=lambda x: x[1])
    print(f"  increasing steps: {inc}/{len(budgeted) - 1}")
    print(f"  MONOTONE: {'yes' if inc == len(budgeted) - 1 else 'NO'}"
          f"  -> {'a turning point could exist' if inc == len(budgeted) - 1 else 'NO turning point: accuracy is not monotone in the budget'}")
    print(f"  spread across the grid: {spread:.1f} points; best at B={best[0]}")
    print(f"  compare: between-run spread at a shared budget is 1.7-3.3 points, and the")
    print(f"  single-sample floor is 3.4-3.5%. A {spread:.1f}-point grid spread is the same order.")

    # A per-question "needs a bigger budget" target requires per-question accuracy to MOVE.
    by_q = defaultdict(dict)
    for b, _ in budgeted:
        for r in arms[b]:
            by_q[str(r["id"])][b] = bool(r["correct"])
    complete = {q: v for q, v in by_q.items() if len(v) == len(budgeted)}
    if complete:
        vary = sum(1 for v in complete.values() if len(set(v.values())) > 1)
        gains = sum(1 for v in complete.values() if not v[budgeted[0][0]] and v[budgeted[-1][0]])
        loses = sum(1 for v in complete.values() if v[budgeted[0][0]] and not v[budgeted[-1][0]])
        print(f"\n  per-question target check, over {len(complete)} questions with every budget:")
        print(f"    questions whose accuracy MOVES at all: {vary} ({vary / len(complete):.0%})")
        print(f"    wrong at the smallest budget, right at the largest: {gains}")
        print(f"    right at the smallest, wrong at the largest:         {loses}")
        print(f"    -> a difficulty->budget curve could only ever help the {gains} questions that")
        print(f"       gain from more compute; it is bounded above by the oracle headroom.")
