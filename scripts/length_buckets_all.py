"""The length-correctness relationship across every model and both benchmarks.

Companion to length_buckets.py, which showed the budgeted arms are mechanically pinned at the cap
(median reasoning == the budget, so the bucket analysis is uninformative there) while the UNBUDGETED
arms show a strong negative correlation between reasoning length and correctness. This checks whether
that holds everywhere, because if it does it is a statement about the model rather than about MATH500.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

EDGES = [0, 2000, 12000, 24000, 48000, float("inf")]
LABELS = ["<2K", "2-12K", "12-24K", "24-48K", ">=48K"]


def bk(t):
    for i in range(len(EDGES) - 1):
        if EDGES[i] <= t < EDGES[i + 1]:
            return LABELS[i]
    return LABELS[-1]


def load(model, dataset):
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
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
            out["unbud" if b in (-1, None) else int(b)].append(r)
    return defaultdict(list, {k: v for k, v in out.items() if len(v) >= 40})


def corr(xs, ys):
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return float("nan")
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5
    return num / den if den else float("nan")


for model, ds in (("qwen3-4b", "math500"), ("qwen3.8-27b", "math500"), ("qwq-32b", "math500"),
                  ("r1-distill-7b", "aime_combined"), ("qwen3-4b", "aime_combined")):
    arms = load(model, ds)
    if not arms:
        continue
    print(f"=== {model} / {ds} ===")
    for b in sorted(arms, key=lambda x: (x == "unbud", x)):
        recs = arms[b]
        acc = sum(bool(r["correct"]) for r in recs) / len(recs)
        cells = []
        for lab in LABELS:
            g = [r for r in recs if bk(r.get("reasoning_tokens") or 0) == lab]
            if g:
                k = sum(bool(r["correct"]) for r in g)
                cells.append(f"{lab} {k}/{len(g)}")
        r_ = corr([r.get("reasoning_tokens") or 0 for r in recs],
                  [bool(r["correct"]) for r in recs])
        c_med = statistics.median([r.get("reasoning_tokens") or 0 for r in recs
                                   if r.get("correct")]) if any(r["correct"] for r in recs) else 0
        w = [r.get("reasoning_tokens") or 0 for r in recs if not r.get("correct")]
        w_med = statistics.median(w) if w else 0
        print(f"  {str(b):>8} n={len(recs):>4} acc={acc:>6.1%}  r={r_:+.3f}  "
              f"med_correct={c_med:>6,.0f} med_wrong={w_med:>6,.0f}  " + "  ".join(cells))
    print()
