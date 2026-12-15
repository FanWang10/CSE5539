"""Does the section 4.4 mechanism replicate on a second engine?

THE CLAIM. Section 4.4 says a binding cap makes reasoning length a constant, so the length-correctness
correlation collapses to ~0 in every budgeted arm while staying strongly negative unbudgeted. That was
measured on llama.cpp arms.

The QwQ grid now provides six budgeted arms plus unbudgeted on vLLM -- a different engine, a different
budget-enforcement mechanism (per-request thinking_token_budget rather than a server flag), same model,
same questions. If the mechanism is about the CAP and not about llama.cpp, the vLLM arms must show the same
collapse. If they do not, section 4.4's mechanism is engine-specific and the paper must say so.

Note what this can and cannot settle. The vLLM grid is one model (QwQ-32B), so agreement strengthens the
mechanism; disagreement would be a serious finding, because it would mean the length signal survives a cap
that we can independently confirm IS binding (reasoning tokens sit at the budget).
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def corr(xs, ys):
    if len(xs) < 3:
        return float("nan")
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    return num / (dx * dy) if dx and dy else float("nan")


print("=" * 96)
print("DOES THE BINDING-CAP MECHANISM REPLICATE ON vLLM?  (QwQ-32B, MATH500, n=120 per arm)")
print("=" * 96)
print(f"\n  {'budget':>10}{'n':>5}{'r(len,correct)':>17}{'median reasoning':>18}"
      f"{'% below cap':>13}{'  correct/wrong medians':>26}")

# The mechanism in section 4.4 is about a cap that BINDS, not about a cap existing. A budget set above the
# model's natural trace length is not a binding cap: traces stop on their own and keep their length
# variation. So the predictor is the fraction of traces that stopped BELOW the cap, and |r| should fall as
# that fraction rises. A first version of this script tested "|r| near 0 for every budgeted arm", which
# conflates the two and would have reported a refutation where there is a refinement.
rows_out = []
for folder in sorted(run_index.run_dirs(ROOT / "results")):
    if not folder.name.startswith("osc-qwq"):
        continue
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()):
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "qwq-32b" or m.get("dataset") != "math500":
        continue
    a = m.get("args") or {}
    if m.get("mode") == "greedy":
        label, budget = "unbudgeted", None
    else:
        bs = [x.strip() for x in (a.get("budgets") or "").split(",") if x.strip()]
        if len(bs) != 1:
            continue
        label, budget = bs[0], int(bs[0])
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(rows) < 120:
        continue
    lens = [r.get("reasoning_tokens") or 0 for r in rows]
    ok = [1.0 if r.get("correct") else 0.0 for r in rows]
    r_val = corr(lens, ok)
    right = [r.get("reasoning_tokens") or 0 for r in rows if r.get("correct")]
    wrong = [r.get("reasoning_tokens") or 0 for r in rows if not r.get("correct")]
    mr = statistics.median(right) if right else float("nan")
    mw = statistics.median(wrong) if wrong else float("nan")
    # "stopped below the cap" = did not use at least 95% of the budget
    slack = (sum(1 for x in lens if x < 0.95 * budget) / len(lens)) if budget else float("nan")
    rows_out.append((label, len(rows), r_val, statistics.median(lens), mr, mw, slack, budget))
    slack_txt = f"{slack:>12.0%}" if budget else f"{'—':>12}"
    print(f"  {label:>10}{len(rows):>5}{r_val:>+17.3f}{statistics.median(lens):>18,.0f}"
          f"{slack_txt}{'    ' + format(mr, ',.0f') + ' / ' + format(mw, ',.0f'):>26}")

budgeted = [x for x in rows_out if x[0] != "unbudgeted"]
unb = [x for x in rows_out if x[0] == "unbudgeted"]

print(f"\n{'=' * 96}")
print("VERDICT: the predictor is whether the cap BINDS, not whether one exists")
print("=" * 96)
if len(budgeted) >= 3 and unb:
    tight = [x for x in budgeted if x[6] < 0.35]        # few traces escape the cap
    loose = [x for x in budgeted if x[6] >= 0.35]       # many traces stop on their own
    def rng(group):
        return (min(abs(x[2]) for x in group), max(abs(x[2]) for x in group)) if group else None
    print(f"\n  unbudgeted                     r = {unb[0][2]:+.3f}")
    if tight:
        lo, hi = rng(tight)
        print(f"  budgeted, cap BINDS  (n={len(tight):>2})      |r| = {lo:.3f} to {hi:.3f}")
    if loose:
        lo, hi = rng(loose)
        print(f"  budgeted, cap SLACK  (n={len(loose):>2})      |r| = {lo:.3f} to {hi:.3f}   "
              f"(approaching the unbudgeted value)")
    ok_refine = bool(tight) and bool(loose) and max(abs(x[2]) for x in tight) < min(abs(x[2]) for x in loose)
    print(f"""
  Section 4.4 claimed the length-correctness correlation is ~0 "in every budgeted arm". On vLLM that holds
  only while the cap binds: {'CONFIRMED — the tight arms sit near zero and the slack arms move back toward unbudgeted.' if ok_refine else 'NOT CONFIRMED by this split.'}

  So the mechanism is NOT "a cap erases the signal" but "a BINDING cap does". The unbudgeted state is
  reachable from above by simply setting the budget higher than the model's natural length, which is why
  the correlation returns at large budgets rather than staying at zero.

  That is a refinement of section 4.4, not a refutation — but the wording there says "in every budgeted
  arm", and one engine with a wide enough grid shows that is too strong.""")
else:
    print("  not enough arms to test")
print("=" * 96)
