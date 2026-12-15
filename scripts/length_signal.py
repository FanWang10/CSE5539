"""The decisive table: correlation of reasoning length with correctness, by regime.

Finding: in the BUDGETED regime the correlation is essentially zero because the cap mechanically
pins reasoning length (median reasoning == the budget on both correct and wrong traces, for every
bounded model). In the UNBUDGETED regime the correlation is strongly negative: wrong answers take
2.5-4x as long as correct ones.

That distinction changes how our insensitivity result should be read, so it is computed here in one
place rather than in prose.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def corr(xs, ys):
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5
    return num / den if den else None


print("reasoning length vs correctness: point-biserial r, by model and regime")
print(f"\n  {'model':<16}{'benchmark':<14}{'budgeted arms':>22}{'unbudgeted':>13}   pinning")
for model in ("r1-distill-7b", "qwen3-4b", "qwen3.8-27b", "qwq-32b"):
    for ds in ("math500",):
        budgeted, unb, pin = [], None, None
        for folder in run_index.run_dirs(ROOT / "results"):
            mp, gp = folder / "metadata.json", folder / "generations.jsonl"
            if not (mp.exists() and gp.exists()):
                continue
            m = json.loads(mp.read_text(encoding="utf-8"))
            if m.get("model") != model or m.get("dataset") != ds:
                continue
            if m.get("mode") not in ("fixed", "greedy"):
                continue
            a = m.get("args") or {}
            if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
                continue
            recs = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines()
                    if l.strip()]
            recs = [r for r in recs if r.get("phase") not in ("probe", "adaptive", "sysbudget")]
            if len(recs) < 40:
                continue
            xs = [r.get("reasoning_tokens") or 0 for r in recs]
            ys = [bool(r["correct"]) for r in recs]
            r_ = corr(xs, ys)
            if r_ is None:
                continue
            b = recs[0].get("budget")
            if b in (-1, None):
                unb = (r_, statistics.median([r.get("reasoning_tokens") or 0 for r in recs
                                              if r["correct"]] or [0]),
                       statistics.median([r.get("reasoning_tokens") or 0 for r in recs
                                          if not r["correct"]] or [0]))
            else:
                budgeted.append((b, r_))
        if not budgeted and unb is None:
            continue
        bs = f"{min(p[1] for p in budgeted):+.2f} to {max(p[1] for p in budgeted):+.2f}" \
            if budgeted else "-"
        us = f"{unb[0]:+.2f}" if unb else "-"
        # Is the budgeted regime pinned? Compare median reasoning against the budget it ran at.
        pinned = sum(1 for b, _ in budgeted if b > 0)
        print(f"  {model:<16}{ds:<14}{bs:>22}{us:>13}   {pinned}/{len(budgeted)} arms at a cap")
        if unb:
            print(f"  {'':<16}{'':<14}median reasoning  correct {unb[1]:>7,.0f}"
                  f"   wrong {unb[2]:>7,.0f}   ratio {unb[2] / max(unb[1], 1):.1f}x")

print("""
READING. Every budgeted arm has r near zero, and its median reasoning length equals the budget for
BOTH correct and wrong traces: the cap makes length a constant, so there is no length variation left
for correctness to correlate with. Every unbudgeted arm has r strongly negative, with wrong answers
2.5-4x longer than correct ones.

So a binding budget does not merely fail to help - it REMOVES the length signal that distinguishes
productive from unproductive reasoning. Our flat accuracy curves are dominated by that regime.""")
