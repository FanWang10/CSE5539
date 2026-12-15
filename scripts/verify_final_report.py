"""Recompute the final report's headline numbers from results/**/generations.jsonl.

TODO.md item 10 ("final check: numbers against results") is still open, and it is the one remaining technical
task on the list. This does it: every value the report states is recomputed from the records that the final
grid actually wrote, and any disagreement is printed as a mismatch.

The final grid is identifiable by folder prefix:
    final-unbudgeted-<model>-math500    one arm, no cap
    final-cap-<model>-math500           5 budgets x 120
    final-force-<model>-math500         5 budgets x 120
    mech-*                              two budgets x 120, one intervention each

    python -u scripts/verify_final_report.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

FAIL: list = []


def check(name: str, got, want, tol):
    ok = want is None or (got is not None and abs(got - want) <= tol)
    print(f"  [{'ok  ' if ok else 'FAIL'}] {name:<56}"
          f"{'n/a' if got is None else f'{got:,.1f}':>10}   "
          f"{'(measured)' if want is None else f'says {want}'}")
    if not ok:
        FAIL.append((name, got, want))


def load(prefix: str):
    """Rows of the single arm whose folder name starts with `prefix`."""
    hits = [p for p in run_index.run_dirs(ROOT / "results") if p.name.startswith(prefix)]
    if not hits:
        return None, None
    d = sorted(hits)[-1]
    rows = [json.loads(l) for l in (d / "generations.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    return rows, meta


def by_budget(rows):
    out: dict = {}
    for r in rows:
        b = r.get("budget")
        if b is None:
            continue
        out.setdefault(int(b), []).append(r)
    return {b: v for b, v in sorted(out.items()) if len(v) >= 100}


def m(rows, key):
    return statistics.mean(r.get(key) or 0 for r in rows)


def acc(rows):
    return sum(1 for r in rows if r.get("correct")) / len(rows)


for model, label in (("r1-7b", "R1-Distill-Qwen-7B"), ("qwen3-4b", "Qwen3-4B")):
    print("=" * 100)
    print(f"{label}")
    print("=" * 100)

    un, _ = load(f"final-unbudgeted-{model}-math500")
    cap, _ = load(f"final-cap-{model}-math500")
    frc, _ = load(f"final-force-{model}-math500")
    if un is None or cap is None or frc is None:
        print(f"  missing arms for {model} (un={un is not None} cap={cap is not None} "
              f"force={frc is not None})")
        continue

    u_think, u_ans = m(un, "reasoning_tokens"), m(un, "content_tokens")
    u_tot, u_acc = m(un, "completion_tokens"), acc(un)
    print(f"\n  unbudgeted: thinking {u_think:,.0f}  answer {u_ans:,.0f}  total {u_tot:,.0f}  "
          f"accuracy {u_acc:.1%}  (n={len(un)})")
    if model == "r1-7b":
        check("R1-7B unbudgeted thinking tokens", u_think, 3100, 150)
        check("R1-7B unbudgeted answer tokens", u_ans, 350, 50)

    CAPS, FORCE = by_budget(cap), by_budget(frc)
    budgets = sorted(set(CAPS) & set(FORCE))
    print(f"\n  {'B':>6}{'cap acc':>9}{'force acc':>11}{'d':>8}{'cap think':>11}{'cap ans':>9}"
          f"{'total':>9}{'vs unbud':>10}")

    for b in budgets:
        ca, fa = acc(CAPS[b]), acc(FORCE[b])
        ct, cn = m(CAPS[b], "reasoning_tokens"), m(CAPS[b], "content_tokens")
        ctot = m(CAPS[b], "completion_tokens")
        save = 1 - ctot / u_tot
        # accuracy deltas are FRACTIONS out of acc(); the report states POINTS, so scale here.
        print(f"  {b:>6}{ca:>8.1%}{fa:>10.1%}{(fa - ca) * 100:>+7.1f}{ct:>11,.0f}{cn:>9,.0f}"
              f"{ctot:>9,.0f}{save:>9.1%}")
        if model == "r1-7b" and b == 1024:
            check("R1-7B B=1024 cap answer tokens", cn, 616, 12)
            sr = 1 - ct / u_think
            check("R1-7B B=1024 claimed thinking saving (%)", sr * 100, 69, 2)
            check("R1-7B B=1024 real total saving (%)", save * 100, 54, 2)
            check("R1-7B B=1024 answer growth", cn - u_ans, 265, 25)
            # The realized mean thinking length is BELOW the budget because a cap is a ceiling and some
            # traces stop on their own. An earlier version of this check expected 1024 and reported a
            # false mismatch; the report's 69% is computed from the realized mean, which is correct.
            print(f"         (cap is a ceiling: realized thinking {ct:,.0f} < requested {b}; "
                  f"{1 - ct / b:.0%} of traces stopped early)")

    d_pts = [(b, (acc(FORCE[b]) - acc(CAPS[b])) * 100) for b in budgets]
    print(f"\n  forcing minus capping, in accuracy points: "
          f"{[(b, round(d, 1)) for b, d in d_pts]}")
    print(f"  forcing is never MORE ACCURATE than capping at any budget: "
          f"{all(d <= 1e-9 for _, d in d_pts)}")

    # ---- the mechanism arms, both budgets each -----------------------------------------------
    # THE RIGHT BASELINE IS THE CAP ARM AT THE SAME BUDGET, not the unbudgeted arm. The mechanism arms
    # change one thing on top of a cap, so comparing them to unbudgeted mixes two effects and inflates
    # every delta. An earlier version of this script did exactly that and reported the answer cap as
    # costing 18 points when the report's 11-12 is the same-budget figure and is correct.
    print(f"\n  mechanism arms, compared to the cap arm at the SAME budget:")
    print(f"    {'arm':<20}{'B':>6}{'acc':>8}{'vs cap':>9}{'answer':>9}{'vs cap':>9}{'total':>9}{'vs cap':>9}")
    for tag in ("mech-anscap512", "mech-anscap8192", "mech-exit-plain", "mech-exit-qwen",
                "mech-boundary"):
        rows, _ = load(f"{tag}-{model}-math500")
        if rows is None:
            continue
        for b, sub in by_budget(rows).items():
            if b not in CAPS:
                continue
            base = CAPS[b]
            dacc = (acc(sub) - acc(base)) * 100
            dans = m(sub, "content_tokens") - m(base, "content_tokens")
            dtot = m(sub, "completion_tokens") - m(base, "completion_tokens")
            print(f"    {tag:<20}{b:>6}{acc(sub):>7.1%}{dacc:>+8.1f}{m(sub, 'content_tokens'):>9,.0f}"
                  f"{dans:>+9,.0f}{m(sub, 'completion_tokens'):>9,.0f}{dtot:>+9,.0f}")
            if tag == "mech-anscap512" and model == "r1-7b" and b == 1024:
                check("  answer cap 512, points lost vs same-budget cap", -dacc, 11.5, 1.0)
            if model == "r1-7b" and b == 1024 and tag == "mech-exit-plain":
                saved = 1 - m(sub, "completion_tokens") / m(base, "completion_tokens")
                check("  exit sentence, total tokens saved vs same-budget cap (%)",
                      saved * 100, 26, 3)
            if model == "qwen3-4b" and b == 1024 and tag == "mech-exit-plain":
                saved = 1 - m(sub, "completion_tokens") / m(base, "completion_tokens")
                check("  exit sentence, total tokens saved vs same-budget cap (%): Qwen3-4B",
                      saved * 100, 8, 3)

print()
print("=" * 100)
if FAIL:
    print(f"{len(FAIL)} MISMATCH(ES) -- the report states a value the records do not support:")
    for name, got, want in FAIL:
        print(f"  {name}: records {got:,.1f} vs report {want}")
else:
    print("every stated value matches the records")
print("=" * 100)
