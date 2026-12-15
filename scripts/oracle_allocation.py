#!/usr/bin/env python3
"""Oracle allocation bounds: how much headroom does per-question budget choice actually have?

The proposal lists an oracle as a baseline. Because every arm here reuses the same question
ids, the per-question outcomes can be paired offline, which answers two questions that no
single-arm result can:

  * **Which questions are ever solved at any budget?** Questions no arm ever solves are
    unreachable and set the accuracy ceiling; oracle allocation cannot exceed it.
  * **If each question were given the cheapest budget that works, what would it cost?**
    That is the realistic target for a per-question allocator, and comparing it to the best
    fixed budget says whether the macro layer has room to help at all.

Everything is computed from recorded outcomes, so it needs no GPU and cannot be confounded by
sampling noise between arms.

    python -u scripts/oracle_allocation.py
    python -u scripts/oracle_allocation.py --model r1-distill-7b --dataset math500
"""

from __future__ import annotations

import argparse
import collections
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# Which recorded runs count as a "policy" with a per-question outcome and a token cost.
COST_KEYS = ("completion_tokens",)


def read_questions(folder: Path, budget: str | None = None):
    """Return {question_id: outcome} for one run, restricted to one budget if given.

    A run that sweeps several budgets (the `fixed` arm) writes one record per
    (question, budget) into a single file. Rows must be filtered by budget BEFORE
    grouping, otherwise the costs of several budgets get summed into one question and
    every number derived from them is wrong.
    """
    path = folder / "generations.jsonl"
    if not path.exists():
        return {}
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if budget is not None and str(row.get("budget")) != str(budget):
                continue
            rows.append(row)

    groups = collections.OrderedDict()
    for row in rows:
        groups.setdefault(str(row.get("id")), []).append(row)

    out = {}
    for qid, records in groups.items():
        choices = [r for r in records if r.get("phase") == "adaptive_choice"]
        if choices:
            chosen = choices[-1]
            out[qid] = {"correct": bool(chosen.get("correct")),
                        "tokens": chosen.get("completion_tokens", 0),
                        "level": chosen.get("level"),
                        "budget": str(chosen.get("budget"))}
            continue
        if any(r.get("phase") == "probe" for r in records):
            continue
        traces = [r for r in records if "consensus_answer" not in r] or records
        out[qid] = {"correct": bool(traces[-1].get("correct")) if len(traces) == 1 else _vote_correct(traces),
                    "tokens": sum(t.get("completion_tokens", 0) for t in traces),
                    "level": traces[-1].get("level"),
                    "budget": str(traces[-1].get("budget"))}
    return out


def _vote_correct(traces: list) -> bool:
    """Majority-vote correctness, recomputed rather than read from any single trace."""
    sys_path_inserted = True
    import grading
    counts = collections.Counter(
        grading.normalize(t.get("prediction")) for t in traces if t.get("prediction"))
    if not counts:
        return False
    top = max(counts, key=lambda k: counts[k])
    rep = next(t for t in traces if grading.normalize(t.get("prediction")) == top)
    dataset = str(rep.get("dataset") or "math").lower()
    grade_as = "strategyqa" if dataset == "strategyqa" else ("gsm8k" if "gsm8k" in dataset else "math")
    return grading.grade(rep.get("prediction"), rep.get("gold"), grade_as)


def load_arms(model: str, dataset: str, min_questions: int = 16):
    arms = {}
    for folder in sorted(RESULTS.glob("*")):
        if not folder.is_dir() or folder.name in ("analysis", "_archive"):
            continue
        # A run carrying REJECTED.md is an invalid measurement kept only as a record. It must
        # not contribute to the bounds: the first alloc-only attempt reported a plausible
        # 83.3% at 4,430 tok/query while having measured a fixed-budget generate.
        if (folder / "REJECTED.md").exists():
            continue
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue

        # Discover which budgets this run contains, then read each separately.
        raw = (folder / "generations.jsonl")
        if not raw.exists():
            continue
        budgets = set()
        for line in raw.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    budgets.add(str(json.loads(line).get("budget")))
                except json.JSONDecodeError:
                    continue

        for budget in sorted(budgets):
            questions = read_questions(folder, budget)
            if len(questions) < min_questions:
                continue
            mode = meta.get("mode", "?")
            label = (f"{mode} B={budget}" if budget not in ("None", "unbudgeted", "-1")
                     else f"{mode} unbudgeted")
            # Disambiguate if two directories produce the same label.
            if label in arms:
                label = f"{label} ({folder.name[-6:]})"
            arms[label] = {
                "questions": questions,
                "mode": mode, "budget": budget, "folder": folder.name,
            }
    return arms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--dataset", default="math500")
    parser.add_argument("--min-questions", type=int, default=16)
    args = parser.parse_args()

    arms = load_arms(args.model, args.dataset, args.min_questions)
    if not arms:
        print(f"no arms with >= {args.min_questions} questions for {args.model} on {args.dataset}")
        return

    # Restrict to questions every arm answered, so the comparison is paired.
    common = None
    for arm in arms.values():
        ids = set(arm["questions"])
        common = ids if common is None else (common & ids)
    common = sorted(common or [])
    if not common:
        print("arms share no common questions; cannot pair")
        return

    print(f"=== oracle allocation: {args.model} on {args.dataset} ===")
    print(f"paired questions (present in every arm): {len(common)}\n")

    print(f"{'arm':<28}{'n':>4}{'acc':>8}{'tok/query':>11}")
    ordered = sorted(
        arms.items(),
        key=lambda kv: statistics.mean(v["tokens"] for v in kv[1]["questions"].values()))
    for label, arm in ordered:
        subset = {q: arm["questions"][q] for q in common}
        acc = statistics.mean(v["correct"] for v in subset.values())
        tok = statistics.mean(v["tokens"] for v in subset.values())
        print(f"{label:<28}{len(subset):>4}{acc:>8.1%}{tok:>11,.0f}")

    # Cheapest successful budget per question, and whether any arm ever solves it.
    per_question = collections.defaultdict(list)
    for label, arm in arms.items():
        for qid in common:
            info = arm["questions"][qid]
            per_question[qid].append((info["tokens"], info["correct"], label))

    never_solved = [q for q in common if not any(c for _, c, _ in per_question[q])]
    oracle_acc = 1 - len(never_solved) / len(common)
    oracle_tokens = statistics.mean(
        min((t for t, c, _ in per_question[q] if c), default=0) for q in common)

    print(f"\n=== bounds ===")
    print(f"  accuracy ceiling (questions any arm solved)      : {oracle_acc:.1%}"
          f"   ({len(never_solved)} of {len(common)} never solved by anything)")
    print(f"  cost of the cheapest WORKING budget per question : {oracle_tokens:,.0f} tok/query")
    print("    (this is the realistic target for a per-question allocator; it is not a")
    print("     deployable policy, since it needs the answers to choose)")

    fixed_arms = [(k, v) for k, v in arms.items() if v["mode"] == "fixed"]
    best_fixed = (min(fixed_arms, key=lambda kv: statistics.mean(
        q["tokens"] for q in kv[1]["questions"].values()))[1] if fixed_arms else None)
    if best_fixed:
        fixed_tok = statistics.mean(best_fixed["questions"][q]["tokens"] for q in common)
        fixed_acc = statistics.mean(best_fixed["questions"][q]["correct"] for q in common)
        print(f"\n  best fixed budget observed                       : {fixed_acc:.1%} "
              f"at {fixed_tok:,.0f} tok/query")
        print(f"  headroom in tokens if allocation were perfect    : "
              f"{100 * (1 - oracle_tokens / fixed_tok):+.1f}%")
        print(f"  headroom in accuracy if allocation were perfect  : "
              f"{100 * (oracle_acc - fixed_acc):+.1f} points")
        if oracle_tokens >= fixed_tok:
            print("\n  NOTE: perfect allocation is not cheaper than the best fixed budget here.")
            print("  That means the macro layer has little room on this benchmark, and the")
            print("  honest conclusion is that a fixed budget is already near-optimal.")
        elif oracle_acc <= fixed_acc:
            print("\n  NOTE: perfect allocation buys no accuracy, only tokens. Any adaptive")
            print("  claim must then be about efficiency, not correctness.")

    adaptive = {k: v for k, v in arms.items() if v["mode"].startswith("adaptive")}
    if adaptive:
        print(f"\n=== adaptive arms against the bound ===")
        for label, arm in sorted(adaptive.items()):
            subset = {q: arm["questions"][q] for q in common}
            acc = statistics.mean(v["correct"] for v in subset.values())
            tok = statistics.mean(v["tokens"] for v in subset.values())
            gap = tok - oracle_tokens
            print(f"  {label:<26} acc={acc:.1%} tok/q={tok:,.0f}  "
                  f"({gap:+,.0f} vs cheapest-working)")

    out = RESULTS / "oracle_allocation.json"
    out.write_text(json.dumps({
        "model": args.model, "dataset": args.dataset, "paired_questions": len(common),
        "accuracy_ceiling": oracle_acc, "never_solved": never_solved,
        "cheapest_working_tokens": oracle_tokens,
        "arms": {k: {"accuracy": statistics.mean(v["questions"][q]["correct"] for q in common),
                     "tok_per_query": statistics.mean(v["questions"][q]["tokens"] for q in common)}
                 for k, v in arms.items()},
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
