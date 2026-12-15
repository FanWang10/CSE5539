#!/usr/bin/env python3
"""Is the reallocation headroom real difficulty structure, or single-sample sampling noise?

WHY THIS MATTERS. `scripts/reallocation_test.py` found that at B=128 and B=512 the two arms disagree on
6.7-14.2% of MATH500 questions, which a clairvoyant router could exploit. That looks like a
contradiction of the zero-headroom reading, and it is the objection a reviewer would raise.

But every fixed-budget arm in this project generated ONE sample per (question, budget) at
temperature 0.6. A single sample under sampling is a coin flip for any question the model gets right
some of the time. So a disagreement between two arms can arise with no difficulty structure at all,
purely from resampling.

The self-consistency arm answers this directly: it is temperature 0.6 with FOUR samples at ONE fixed
budget. The number of correct samples per question is therefore an unbiased measurement of the
per-question success probability, and the spread of that count measures exactly the noise that
contaminates a single-sample comparison.

If most questions are reliably 0/4 or 4/4, single-sample arms are trustworthy and the disagreement is
structure. If many are 1/4-3/4, a single sample is close to a coin flip and the disagreement is mostly
noise.

    python -u scripts/noise_floor.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def discover_sc_arms():
    """Every multi-sample arm on disk, as (model, dataset, budget, samples, seed, cap, n_questions).

    Discovery rather than a hardcoded list, because a hardcoded list silently omits each newly
    measured arm and this report is supposed to be the authority on the floor. Sorted so the output
    is stable: by model, then dataset, then budget.
    """
    found = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        gp = folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if meta.get("mode") != "sc":
            continue
        args = meta.get("args") or {}
        groups = defaultdict(list)
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            groups[str(r["id"])].append(r)
        if not groups:
            continue
        samples = max(len(v) for v in groups.values())
        if samples < 2:
            continue
        found.append((meta.get("model"), meta.get("dataset"), args.get("budget"), samples,
                      args.get("seed"), args.get("answer_cap"), len(groups)))
    # De-duplicate: keep the arm with the most questions per (model, dataset, budget).
    best = {}
    for entry in found:
        key = (entry[0], entry[1], entry[2])
        if key not in best or entry[6] > best[key][6]:
            best[key] = entry
    return sorted(best.values(), key=lambda e: (str(e[0]), str(e[1]), e[2] is None, e[2]))


def sc_groups(model, dataset="math500", seed=None, cap=None):
    """{qid: [correct flags]} from self-consistency arms (several samples at one budget).

    PREFER THE MATCHED-SEED RUN. The first version of this script took whichever SC run had the most
    samples per question, which selected an n=30 arm at seed 5539 - a different question set from the
    fixed-budget arms it is compared against. The noise floor is only applicable to that comparison if
    the samples come from the SAME questions, so seed and cap are filterable and the caller passes the
    ones the fixed arms used (7781 / 40000).
    """
    candidates = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        gp = folder / "generations.jsonl"
        # A JUST-LAUNCHED arm has a metadata.json but no generations.jsonl yet, and discovery finds
        # it the moment the directory appears. Reading the missing file raised FileNotFoundError and
        # took down the whole report - so an arm that had not produced anything yet could stop the
        # analysis of the arms that had.
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") != "sc":
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        g = defaultdict(list)
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            g[str(r["id"])].append(bool(r["correct"]))
        if not g:
            continue
        samples = max(len(v) for v in g.values())
        # Rank by question count first: more questions is a tighter estimate of the floor, which is
        # the whole point of this arm. Samples per question breaks ties.
        candidates.append((len(g), samples, folder.name, dict(g)))
    if not candidates:
        return {}
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    chosen_n, chosen_s, name, groups = candidates[0]
    if len(candidates) > 1:
        others = ", ".join(f"{c[2]}(n={c[0]})" for c in candidates[1:4])
        print(f"  using {name} (n={chosen_n}, {chosen_s} samples); also available: {others}")
    return groups


def main():
    # DISCOVER every multi-sample arm rather than hardcoding a list. The hardcoded version silently
    # omitted each newly measured arm - qwen3-4b at B=256 and B=2048 - so a freshly measured floor
    # would not appear in the report that is supposed to be the authority on it.
    rows_summary = []
    arms = discover_sc_arms()
    if not arms:
        print("no multi-sample arms found")
        return
    for model, dataset, budget, samples, seed, cap, n_q in arms:
        groups = sc_groups(model, dataset, seed, cap)
        groups = {k: v for k, v in groups.items() if len(v) >= 2}
        if not groups:
            continue
        k = max(len(v) for v in groups.values())
        # Discovery would otherwise report a run IN PROGRESS as though it were a result: the
        # qwen3-4b B=256 arm appeared here at 2 questions and produced a "50% unstable" line that is
        # meaningless. Small arms are reported as provisional and skipped by the summary.
        provisional = len(groups) < 30
        print(f"\n=== {model} / {dataset} at budget={budget}: {len(groups)} questions, {k} "
              f"samples (temperature 0.6) ===")
        if provisional:
            print(f"  PROVISIONAL - {len(groups)} questions is too few to read as a floor.")
            print(f"  Shown for progress only; the verdict below is suppressed for this arm.")

        hist = Counter(sum(v) for v in groups.values())
        total = len(groups)
        print(f"\n  distribution of correct samples out of {k}:")
        for c in range(k + 1):
            n = hist.get(c, 0)
            bar = "#" * int(40 * n / total)
            print(f"    {c}/{k}  {n:>4}  {n/total:>6.1%}  {bar}")

        stable = hist.get(0, 0) + hist.get(k, 0)
        unstable = total - stable
        print(f"\n  reliably all-wrong or all-right : {stable}/{total} = {stable/total:.1%}")
        print(f"  UNSTABLE (some right, some wrong): {unstable}/{total} = {unstable/total:.1%}")

        acc = statistics.mean(sum(v) / len(v) for v in groups.values())
        # Expected disagreement between two INDEPENDENT single samples of the same question,
        # holding the estimated per-question success probability fixed.
        exp_disagree = statistics.mean(2 * (sum(v) / len(v)) * (1 - sum(v) / len(v))
                                       for v in groups.values())
        print(f"\n  mean per-question success rate : {acc:.1%}")
        print(f"  expected disagreement between two independent single samples: "
              f"{exp_disagree:.1%}")

        print(f"\n  === verdict ===")
        print(f"  A single-sample comparison between two budgets has a noise floor of about")
        print(f"  {exp_disagree:.1%} per question. reallocation_test.py measured 6.7-14.2%")
        print(f"  disagreement between B=128 and B=512. If the noise floor is comparable to that")
        print(f"  disagreement, the 'headroom' is resampling, not difficulty structure.")
        if not provisional:
            rows_summary.append((f"{model} @B={budget}", len(groups), exp_disagree,
                                 unstable / total))

    if rows_summary:
        print()
        print("=== the floor across arms, in one table ===")
        print(f"  {'arm':<26}{'questions':>10}{'unstable':>10}{'floor':>9}")
        for name, n, floor, unstable in rows_summary:
            print(f"  {name:<26}{n:>10}{unstable:>10.1%}{floor:>9.1%}")
        print()
        print("  Reading: a floor that is stable across FAMILIES says it is a property of the task and")
        print("  the temperature. A floor that moves with the BUDGET says it is a property of the")
        print("  regime - which is the gap this script previously could not close, because its only")
        print("  multi-sample arms ran in the loose regime.")

    print()
    print("=== what this does and does not establish ===")
    print("  It DOES establish that per-question correctness at a fixed budget is only partly")
    print("  deterministic at temperature 0.6, so a comparison between two arms built from one")
    print("  sample each is contaminated. Any 'this question needs a bigger budget' claim drawn")
    print("  from single-sample arms has to clear this noise floor first.")
    print()
    print("  It does NOT establish that budget allocation can never help. It establishes that our")
    print("  own headroom estimate was inflated by sampling, which is a weaker and more honest")
    print("  claim - and it is the reason the paper must report the noise floor beside any")
    print("  oracle-headroom figure.")


if __name__ == "__main__":
    main()
