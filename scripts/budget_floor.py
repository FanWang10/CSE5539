#!/usr/bin/env python3
"""Extend the fixed-budget grid downward, to find where accuracy actually breaks.

Every budget tested so far (1024, 2048, 4096, unbudgeted) scored the same 80%. That leaves the
interesting question unanswered: where IS the break-even point? If accuracy holds at 512, or 256,
the practical claim becomes much stronger - the model spends far more reasoning than the task
needs.

`models.budget_grid()` starts at 512 because that is what the *allocator* can choose. This script
is for the *baseline sweep*, which should probe well below that.

    python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500
    python -u scripts/budget_floor.py --model r1-distill-7b --dataset aime2024 --budgets 256,512,1024
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grading  # noqa: E402
import models as model_registry  # noqa: E402
from reasoning_client import LlamaServer, generate  # noqa: E402
from run_experiment import (  # noqa: E402
    DATASETS, gold_of, load_dataset, question_of, select, summarize,
)

# The baseline sweep grid. Deliberately goes below the allocator's floor.
DEFAULT_BUDGETS = "128,256,384,512,768,1024"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=model_registry.PRIMARY)
    parser.add_argument("--dataset", default="math500", choices=sorted(DATASETS))
    parser.add_argument("--limit", type=int, default=30, help="0 = all questions")
    parser.add_argument("--budgets", default=DEFAULT_BUDGETS)
    parser.add_argument("--no-stratify", action="store_true")
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--max-tokens", type=int, default=16384)
    # 40000 characters, not 3000: a tight thinking budget relocates work into the answer
    # channel (see docs/findings/answer_relocation.md), so a small cap silently truncates exactly the runs
    # under test. At B=128 a 3000-character cap fired on 43% of generations.
    parser.add_argument("--answer-cap", type=int, default=40000)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=5539)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--no-logprobs", action="store_true")
    parser.add_argument("--system-prompt", default=None)
    args = parser.parse_args()

    spec = model_registry.spec(args.model)
    if not spec["path"].exists():
        parser.error(f"model file missing: {spec['path']}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    folder = args.output or (ROOT / "results" / f"{stamp}_fixed_{args.model}_{args.dataset}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metadata.json").write_text(json.dumps({
        "mode": "fixed", "model": args.model, "dataset": args.dataset,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "args": vars(args) | {"output": str(folder)},
        "model_spec": {k: str(v) for k, v in spec.items()},
        "note": "Budget-floor sweep: extends the fixed grid below the allocator's 512 floor to "
                "locate the break-even point where accuracy actually degrades.",
    }, indent=2) + "\n")

    rows = select(load_dataset(args.dataset), args.limit, not args.no_stratify, args.seed)
    budgets = [int(b) for b in args.budgets.split(",")]
    grade_as = DATASETS[args.dataset]["grade_as"]

    print(f"output : {folder}")
    print(f"model  : {args.model}   dataset: {args.dataset}   questions: {len(rows)}")
    print(f"budgets: {budgets}   (allocator floor is 512)\n", flush=True)

    records = []
    started = time.time()

    for budget in sorted(budgets):
        print(f"##### budget={budget} #####", flush=True)
        server = LlamaServer(spec["path"], spec["key"], port=spec["port"], ctx=spec["ctx"],
                             kv=spec["kv"], budget=budget, threads=8)
        try:
            server.start()
        except Exception as exc:
            print(f"  server failed: {exc}", flush=True)
            continue
        try:
            for position, row in enumerate(rows, 1):
                try:
                    result = generate(server, question_of(row), system_prompt=args.system_prompt,
                                      max_tokens=args.max_tokens, temperature=args.temperature,
                                      answer_cap=args.answer_cap,
                                      want_logprobs=not args.no_logprobs,
                                      timeout=args.timeout)
                except Exception as exc:
                    print(f"  [{position}/{len(rows)}] ERROR {exc}", flush=True)
                    continue
                gold = gold_of(row, args.dataset)
                prediction = grading.extract_answer(result.content, grade_as)
                if prediction is None and result.reasoning:
                    prediction = grading.extract_answer(result.reasoning, grade_as)
                record = {
                    "dataset": args.dataset, "id": str(row.get("id")),
                    "level": row.get("level"), "subject": row.get("subject"),
                    "gold": gold, "budget": budget, "prediction": prediction,
                    "correct": grading.grade(prediction, gold, grade_as) if not result.error else False,
                    **result.to_dict(),
                }
                records.append(record)
                with (folder / "generations.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(f"  [{position}/{len(rows)}] {str(row.get('id'))[:18]:<18} "
                      f"L{row.get('level')} reason={result.reasoning_tokens:<5} "
                      f"tok={result.completion_tokens:<6} ok={record['correct']}", flush=True)
        finally:
            server.stop()
            time.sleep(8)

    # Per-budget summary, plus the break-even point.
    print("\n=== accuracy and cost by budget ===")
    print(f"{'budget':>8}{'n':>5}{'accuracy':>11}{'tok/query':>11}{'reasoning':>11}{'answer':>9}{'capped':>8}")
    table = []
    for budget in sorted(budgets):
        subset = [r for r in records if r["budget"] == budget and not r.get("error")]
        if not subset:
            continue
        row = {
            "budget": budget,
            "n": len(subset),
            "accuracy": statistics.mean(bool(r["correct"]) for r in subset),
            "tok_per_query": statistics.mean(r["completion_tokens"] for r in subset),
            "reasoning": statistics.mean(r["reasoning_tokens"] for r in subset),
            "answer": statistics.mean(r["content_tokens"] for r in subset),
            "capped": statistics.mean(1 if r.get("truncated_by_answer_cap") else 0 for r in subset),
        }
        table.append(row)
        print(f"{budget:>8}{row['n']:>5}{row['accuracy']:>11.1%}{row['tok_per_query']:>11,.0f}"
              f"{row['reasoning']:>11,.0f}{row['answer']:>9,.0f}{row['capped']:>8.0%}")

    if table:
        best = max(table, key=lambda r: r["accuracy"])
        cheapest = min(table, key=lambda r: r["tok_per_query"])
        print(f"\n  best accuracy : {best['accuracy']:.1%} at B={best['budget']} "
              f"({best['tok_per_query']:,.0f} tok/query)")
        print(f"  cheapest      : {cheapest['tok_per_query']:,.0f} tok/query at B={cheapest['budget']} "
              f"({cheapest['accuracy']:.1%})")
        # Locate where accuracy first falls materially below the best.
        threshold = best["accuracy"] - 0.05
        breaking = [r for r in sorted(table, key=lambda r: r["budget"]) if r["accuracy"] < threshold]
        if breaking:
            print(f"  accuracy falls >5 points below best at B={breaking[0]['budget']} "
                  f"({breaking[0]['accuracy']:.1%})")
        else:
            print("  accuracy never falls more than 5 points below the best within this grid")
        print(f"\n  If accuracy holds at the smallest budget, the model was reasoning far more "
              f"than the task required.")

    summary = {
        "config": vars(args) | {"output": str(folder)},
        "elapsed_seconds": round(time.time() - started, 1),
        "by_budget": table,
        "overall": summarize(records),
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nwrote {folder}")


if __name__ == "__main__":
    main()
