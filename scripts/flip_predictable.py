#!/usr/bin/env python3
"""Can you tell, before it costs you, that a cap is about to make a question more expensive?

THE QUESTION THIS ANSWERS. We measured that 17-44% of individual questions cost MORE under a thinking cap than
without one (section 4.2). That is a diagnosis. The obvious next question is whether it is actionable: if a
deployment could tell which questions will flip, it would cap the rest and leave those alone.

THREE RULES, AND THE GAP BETWEEN THEM. Let t0 be a question's total tokens unbudgeted and t1 under the cap.

    never cap      sum(t0)                 the baseline
    always cap     sum(t1)                 what a fixed-budget table does
    oracle         sum(min(t0_i, t1_i))    cap exactly the questions it helps

The oracle is free and clairvoyant -- it is a ceiling, not a method -- but it is the right yardstick because it
separates two questions the literature conflates: does a cap help on average, and could a RULE capture the part
of it that helps. Then we ask how much of the gap between "always cap" and the oracle is predictable from
information available BEFORE or DURING generation.

WHAT IS AVAILABLE WITHOUT RUNNING THE UNBUDGETED ARM. This matters: a rule that needs the unbudgeted trace
first has already paid the cost it was meant to avoid. The records carry difficulty level, prompt length,
subject, time-to-first-token, mean log-probability, and a four-bin entropy profile -- all of which a deployment
either knows up front (level, prompt) or observes while generating (ttft, logprobs, entropy).

    python -u scripts/flip_predictable.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

CAP, SEED, TEMP = 40000, 7781, 0.6


def pair(model, dataset, budget):
    """Matched per-question records for the unbudgeted arm and one capped arm."""
    base, cap = {}, {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        a = m.get("args") or {}
        if (m.get("model") != model or m.get("dataset") != dataset
                or a.get("answer_cap") != CAP or a.get("seed") != SEED
                or a.get("temperature") != TEMP):
            continue
        mode = m.get("mode")
        if mode not in ("greedy", "fixed"):
            continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        for r in rows:
            if mode == "greedy":
                base[str(r.get("id"))] = r
            elif r.get("budget") == budget:
                cap[str(r.get("id"))] = r
    return base, cap


def one(model, budget, label):
    base, cap = pair(model, "math500", budget)
    shared = sorted(set(base) & set(cap))
    if len(shared) < 60:
        print(f"\n  {model} B={budget}: only {len(shared)} matched questions, skipped")
        return
    rows = []
    for q in shared:
        t0 = base[q].get("completion_tokens") or 0
        t1 = cap[q].get("completion_tokens") or 0
        r0 = base[q].get("reasoning_tokens") or 0
        r1 = cap[q].get("reasoning_tokens") or 0
        a0 = base[q].get("content_tokens") or 0
        a1 = cap[q].get("content_tokens") or 0
        rows.append(dict(
            q=q, t0=t0, t1=t1, flip=a1 > a0 + (r0 - r1),
            ok0=bool(base[q].get("correct")), ok1=bool(cap[q].get("correct")),
            level=base[q].get("level"), prompt=base[q].get("prompt_tokens") or 0,
            mlp=cap[q].get("mean_logprob"), ttft=cap[q].get("ttft_seconds"),
            ent=cap[q].get("step_entropies") or [],
            subj=base[q].get("subject") or "?",
        ))

    never = sum(x["t0"] for x in rows)
    always = sum(x["t1"] for x in rows)
    # COST-ONLY ORACLE: picks the cheaper trace per question, ignoring whether it is CORRECT. This is the right
    # bound on how much a cost rule could save, and the WRONG thing to recommend, because it will happily pick a
    # cheaper trace that got the question wrong. It is reported as a bound and labelled as one.
    oracle_cost = sum(min(x["t0"], x["t1"]) for x in rows)
    # ACCURACY-SAFE ORACLE: prefer the capped trace only when it is cheaper AND no less correct than the
    # unbudgeted one. This is the version a deployment could actually accept, and it is the one to quote.
    oracle_safe = 0
    for x in rows:
        cheaper_and_no_worse = (x["t1"] < x["t0"] and x["ok1"] >= x["ok0"])
        oracle_safe += x["t1"] if cheaper_and_no_worse else x["t0"]
    flips = sum(1 for x in rows if x["flip"])
    flip_wrong = sum(1 for x in rows if x["flip"] and not x["ok1"])
    lost = sum(1 for x in rows if x["ok0"] and not x["ok1"])

    print(f"\n{'=' * 94}")
    print(f"{model} B={budget} {label}  (n={len(rows)})")
    print("=" * 94)
    print(f"  questions that flip (cap costs MORE): {flips}/{len(rows)} = {flips / len(rows):.0%}")
    print(f"  ...of which the capped trace is also WRONG: {flip_wrong}   "
          f"(questions the cap turned from right to wrong: {lost})")
    print(f"\n  {'rule':<32}{'total tokens':>14}{'vs never-cap':>14}{'vs always-cap':>15}")
    print(f"  {'never cap (baseline)':<32}{never:>14,}{0:>13.1%}{always / never - 1:>14.1%}")
    print(f"  {'always cap':<32}{always:>14,}{always / never - 1:>13.1%}{0:>14.1%}")
    print(f"  {'oracle, cost only (NOT usable)':<32}{oracle_cost:>14,}{oracle_cost / never - 1:>13.1%}"
          f"{oracle_cost / always - 1:>14.1%}")
    print(f"  {'oracle, accuracy-safe':<32}{oracle_safe:>14,}{oracle_safe / never - 1:>13.1%}"
          f"{oracle_safe / always - 1:>14.1%}")

    # Is the flip visible in anything known before generation?
    print(f"\n  flip rate by MATH difficulty level (known before generating):")
    print(f"    {'level':>7}{'n':>5}{'flips':>7}{'rate':>8}")
    for lv in sorted({x["level"] for x in rows if x["level"] is not None}):
        sub = [x for x in rows if x["level"] == lv]
        f = sum(1 for x in sub if x["flip"])
        print(f"    {lv:>7}{len(sub):>5}{f:>7}{f / len(sub):>7.0%}")

    print(f"\n  and by the cap's own early signals (observed while generating):")
    print(f"    {'predictor':<28}{'mean if flip':>14}{'mean if not':>13}{'separation':>12}")
    for name, key in (("ttft (s)", "ttft"), ("mean logprob", "mlp"),
                      ("prompt tokens", "prompt")):
        a = [x[key] for x in rows if x["flip"] and x[key] is not None]
        b = [x[key] for x in rows if not x["flip"] and x[key] is not None]
        if not a or not b:
            continue
        ma, mb = statistics.mean(a), statistics.mean(b)
        pooled = statistics.pstdev([x[key] for x in rows if x[key] is not None]) or 1
        print(f"    {name:<28}{ma:>14.3f}{mb:>13.3f}{(ma - mb) / pooled:>11.2f}sd")
    # entropy profile: mean of the four bins, and its trend
    a_ent = [statistics.mean(x["ent"]) for x in rows if x["flip"] and x["ent"]]
    b_ent = [statistics.mean(x["ent"]) for x in rows if not x["flip"] and x["ent"]]
    if a_ent and b_ent:
        pooled = statistics.pstdev([statistics.mean(x["ent"]) for x in rows if x["ent"]]) or 1
        print(f"    {'mean step entropy':<28}{statistics.mean(a_ent):>14.3f}"
              f"{statistics.mean(b_ent):>13.3f}{(statistics.mean(a_ent) - statistics.mean(b_ent)) / pooled:>11.2f}sd")

    # The practical question: how much of the always-cap-to-oracle gap would a PERFECT predictor close?
    # The accuracy-safe oracle is the one quoted: it is the most a deployment could accept without trading
    # accuracy, and here it differs from the cost-only bound by under one point because the cap turns only a
    # single question from right to wrong.
    gap = always - oracle_safe
    print(f"\n  THE ACTIONABLE NUMBER: a perfect pre-generation predictor could take total tokens from")
    print(f"  {always:,} (always cap) to {oracle_safe:,} (accuracy-safe oracle), closing {gap:,} tokens")
    print(f"  = {gap / always:.0%} of the always-cap total, and {abs(oracle_safe / never - 1):.1%} against "
          f"never capping")
    print(f"  where always-capping saves only {abs(always / never - 1):.1%}. So the routing decision is worth")
    print(f"  {abs(oracle_safe / never - 1) / (abs(always / never - 1) or 1):.1f}x the cap's own saving.")
    return dict(never=never, always=always, oracle_safe=oracle_safe, flips=flips, n=len(rows))


print("=" * 94)
print("IS THE PER-QUESTION SIGN REVERSAL PREDICTABLE FROM WHAT A DEPLOYMENT CAN SEE?")
print("=" * 94)
one("qwen3-4b", 64, "(the worst flip rate we measured)")
one("qwen3-4b", 128, "")
one("r1-distill-7b", 512, "")

print(f"\n{'=' * 94}")
print("""HOW TO READ THIS, AND WHAT IT DOES NOT SAY

  The oracle line is the ceiling: a free, clairvoyant router that caps exactly the questions where capping is
  cheaper. It is NOT a method and it is NOT achievable -- it needs the unbudgeted trace, which is the cost the
  cap exists to avoid. It is the correct yardstick because the gap between "always cap" and the oracle is
  exactly the part of the saving that a rule could in principle capture.

  The level and early-signal columns ask whether that gap is visible at all. A separation well under one pooled
  standard deviation means the flip is not linearly separable from these features, and a rule built on them
  would capture little.

  WHAT WOULD MAKE THIS A METHOD rather than a ceiling: a predictor fitted and evaluated on held-out questions,
  reported with the same paired bootstrap we apply to the savings. That is the next step, not this script.""")
print("=" * 94)
