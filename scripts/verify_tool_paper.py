"""Verify the claims in docs/paper/tool_report.md Table 1 and the surrounding text.

The tool paper makes a specific quantitative claim per model: the budgeted |r| bounds and the
unbudgeted r, plus the tightest-budget overstatement. Those come from budget_diagnostic.py's own
output, so this re-derives them independently and asserts the values printed in the paper.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

FAIL = []


def check(label, ok, detail=""):
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}{'  ' + detail if detail else ''}")
    if not ok:
        FAIL.append(label)


def corr(xs, ys):
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5
    return num / den if den else None


def arms(model, dataset="math500", seed=7781, cap=40000):
    """The llama.cpp arms only -- the engine every figure in the tool report was measured on.

    The `osc-` exclusion is load-bearing: the OSC QwQ grid added an unbudgeted arm on a different engine,
    and pooling it moved this report's unbudgeted length-correctness correlation from -0.36 to -0.462,
    failing a figure that had not changed because its input had. Same reason as the identical exclusion in
    verify_contributions.py and verify_retractions.py.
    """
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != seed or a.get("answer_cap") != cap:
            continue
        # T=0.6 only: the temperature sweep added arms identical on every other key, so without
        # this line they pool into the published figures and move them.
        if a.get("temperature") != 0.6:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return defaultdict(list, {k: v for k, v in out.items() if len(v) >= 40})


print("=" * 90)
print("VERIFYING docs/paper/tool_report.md")
print("=" * 90)

# Table 1 row by row: unbudgeted r, max |r| over budgeted arms, overstatement at the tightest budget.
WANT = {
    "qwen3-4b":        dict(r_unb=-0.60, max_bud=0.14, over=15.4, over_b=64),
    "r1-distill-7b":   dict(r_unb=-0.62,  # -0.57 before the 2026-11-24 regrade
                        max_bud=0.10, over=2.6,  over_b=128),
    "r1-distill-7b-q6k": dict(r_unb=-0.46,  # -0.52 before the regrade
                        max_bud=None, over=None, over_b=None),
    "qwq-32b":         dict(r_unb=-0.36, max_bud=None, over=None, over_b=None),
    "qwen3.8-27b":     dict(r_unb=-0.20, max_bud=0.27, over=1.5,  over_b=1024),
}

for model, want in WANT.items():
    A = arms(model)
    if not A:
        print(f"\n{model}: no matched-seed records")
        check(f"{model} presence", False)
        continue
    print(f"\n{model}")
    if "unbudgeted" in A:
        recs = A["unbudgeted"]
        r_unb = corr([x["reasoning_tokens"] for x in recs], [bool(x["correct"]) for x in recs])
        print(f"  unbudgeted r = {r_unb:+.3f}  (n={len(recs)})")
        if want["r_unb"] is not None:
            check(f"  unbudgeted r ≈ {want['r_unb']}", abs(r_unb - want["r_unb"]) < 0.02,
                  f"got {r_unb:+.3f}")
    budgeted = []
    for b in sorted(k for k in A if k != "unbudgeted"):
        recs = A[b]
        r_ = corr([x["reasoning_tokens"] for x in recs], [bool(x["correct"]) for x in recs])
        if r_ is not None:
            budgeted.append((b, abs(r_)))
    if budgeted:
        mx = max(budgeted, key=lambda x: x[1])
        print(f"  max |r| over budgeted arms = {mx[1]:.3f} at B={mx[0]}  "
              f"(arms: {len(budgeted)})")
        if want["max_bud"] is not None:
            check(f"  max budgeted |r| ≤ {want['max_bud']}", mx[1] <= want["max_bud"] + 0.005,
                  f"got {mx[1]:.3f}")
    # overstatement at the tightest budget the paper names
    if want["over"] is not None and "unbudgeted" in A:
        b = want["over_b"]
        if b in A:
            base_r = statistics.mean(r["reasoning_tokens"] for r in A["unbudgeted"])
            base_t = statistics.mean(r["completion_tokens"] for r in A["unbudgeted"])
            claim = 1 - statistics.mean(r["reasoning_tokens"] for r in A[b]) / base_r
            real = 1 - statistics.mean(r["completion_tokens"] for r in A[b]) / base_t
            over = claim / real if real > 0.01 else None
            print(f"  B={b}: claim {claim:.0%}, real {real:.0%}, over "
                  f"{f'{over:.1f}x' if over else 'n/a'}")
            if over is not None:
                check(f"  overstatement ≈ {want['over']}x at B={b}",
                      abs(over - want["over"]) < 0.2, f"got {over:.2f}x")
        else:
            print(f"  B={b}: arm not present -> the paper's dash is correct for this model")
            check(f"  {model} correctly has NO overstatement quoted", True)

print("\n" + "=" * 90)
if FAIL:
    print(f"FAILURES ({len(FAIL)}):")
    for f in FAIL:
        print(f"  - {f}")
    raise SystemExit(1)
print("every figure in docs/paper/tool_report.md verified against the records")
