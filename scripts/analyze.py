#!/usr/bin/env python3
"""Aggregate experiment runs into the accuracy-vs-tokens comparison the proposal promises.

Metrics are recomputed from ``generations.jsonl`` at **question level**, not read from
``summary.json``. That matters for the self-consistency family: those runs append one
record per sampled trace plus a question-level choice record, so naively averaging every
line double-counts traces and understates per-question cost.

Produces:

  * ``results/analysis/table.md``        — one row per run
  * ``results/analysis/pareto.md``       — accuracy/compute trade-off, grouped by setting
  * ``results/analysis/by_level.md``     — per-MATH-level behaviour
  * ``results/analysis/overthinking.md`` — the answer-channel blowup evidence

Cost is reported two ways on purpose. ``tok/query`` is what a deployment pays;
``tok/trace`` normalises across arms that draw different numbers of traces. Comparing
totals across arms with different trace counts is the classic way to make a
self-consistency-family method look efficient or wasteful by accident.

    python -u scripts/analyze.py
    python -u scripts/analyze.py --include-smoke
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

sys_path_inserted = True
import sys
sys.path.insert(0, str(ROOT / "scripts"))
from grading import grade, normalize as grading_normalize

STAMP = re.compile(r"^\d{8}-\d{6}_(?P<mode>[a-z]+)_(?P<model>[^_]+)_(?P<dataset>.+)$")

# Records that represent a whole question rather than a single sampled trace.
CHOICE_KEYS = ("consensus_answer", "phase")


def dataset_for(record: dict) -> str:
    """Map a generation's dataset field onto the grader's answer convention."""
    name = str(record.get("dataset") or "math").lower()
    if name == "strategyqa":
        return "strategyqa"
    if "gsm8k" in name:
        return "gsm8k"
    if name in ("amc23", "aime2024", "aime_validation"):
        return name
    return "math"


def read_generations(folder: Path) -> list:
    path = folder / "generations.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def question_groups(rows: list) -> dict:
    """Group records by question id, in the order they first appear."""
    groups = collections.OrderedDict()
    for row in rows:
        key = str(row.get("id"))
        groups.setdefault(key, []).append(row)
    return groups


def aggregate(folder: Path):
    """Compute question-level metrics for one run directory.

    A single run may sweep several budgets (the `fixed` mode runs its whole budget grid in
    one invocation, reusing the question set). Metrics are therefore computed per budget
    and returned as separate arms, each labelled with its budget.

    Adaptive runs must NOT be split this way. Their probe is written at `probe_budget`
    while the traces are written at the allocated `B_i`, so a budget filter would separate
    a question's probe from its traces. The probe-branch test would then fail and the
    question would be scored by summing trace records on top of the choice record, which
    double-counts and reports the wrong prediction. Adaptive runs therefore stay whole, and
    their label comes from the modal budget actually used for sampling.
    """
    rows = read_generations(folder)
    if not rows:
        return None

    if any(r.get("phase") == "probe" for r in rows):
        arm = _aggregate_rows(rows)
        if not arm:
            return None
        sampled = [r.get("budget") for r in rows if r.get("phase") == "adaptive_choice"]
        if sampled:
            modal = collections.Counter(sampled).most_common(1)[0][0]
            arm["budget_label"] = f"mixed({modal})" if len(set(sampled)) > 1 else str(modal)
            arm["budgets_used"] = sorted({str(b) for b in sampled})
        else:
            arm["budget_label"] = "unfinished"
        return [arm]

    # Split by budget when more than one is present.
    budgets = {r.get("budget") for r in rows if r.get("budget") is not None}
    if len(budgets) > 1:
        arms = []
        for budget in sorted(budgets):
            subset = [r for r in rows if r.get("budget") == budget]
            arm = _aggregate_rows(subset)
            if arm:
                arm["budget_label"] = str(budget)
                arms.append(arm)
        return arms

    arm = _aggregate_rows(rows)
    if arm:
        arm["budget_label"] = str(next(iter(budgets))) if budgets else "unbudgeted"
    return [arm] if arm else None


def _aggregate_rows(rows: list):
    questions = []
    for key, records in question_groups(rows).items():
        # Detect the adaptive path by the CHOICE record, not by the presence of a probe.
        # A probe is written at probe_budget while traces are written at the allocated
        # budget, so any budget-filtered view can contain a choice record without its
        # probe. Keying on the probe silently rerouted those questions to the trace-summing
        # branch, which added the choice record on top of the traces it already totalled and
        # scored the wrong prediction as a result.
        choices = [r for r in records if r.get("phase") == "adaptive_choice"]
        if choices:
            traces = [r for r in records if r.get("phase") == "adaptive"]
            chosen = choices[-1]
            tokens = chosen["completion_tokens"]
            reasoning = chosen["reasoning_tokens"]
            content = chosen["content_tokens"]
            seconds = chosen["seconds"]
            n_traces = chosen.get("traces", len(traces))
            stopped = bool(chosen.get("stopped_early"))
            prediction = chosen.get("prediction")
            correct = bool(chosen.get("correct"))
        elif any(r.get("phase") == "probe" for r in records):
            # A probe with no choice record means the question is UNFINISHED, not cheap.
            # Counting it as a probe-only outcome would report the run's mean cost as
            # roughly one probe, which flattered the adaptive arm by ~2x mid-run.
            continue
        else:
            # Individual trace records only. Self-consistency appends a question-level
            # record carrying "consensus_answer"; that is NOT a trace and must not be
            # counted as one. Older runs predate that field, so the majority vote is
            # recomputed from the traces in every case rather than trusted from the file.
            traces = [r for r in records if not any(k in r for k in CHOICE_KEYS)] or records
            consensus = [r for r in records if "consensus_answer" in r]

            if len(traces) > 1:
                # SC@N outputs the MAJORITY VOTE. Scoring it from the last trace's
                # `correct` flag reports a different quantity entirely, and did: it gave
                # 65% for a run whose vote is 80%.
                counts = collections.Counter(
                    grading_normalize(t.get("prediction")) for t in traces if t.get("prediction"))
                if counts:
                    top_key = max(counts, key=lambda k: counts[k])
                    rep = next(t for t in traces if grading_normalize(t.get("prediction")) == top_key)
                    prediction = rep.get("prediction")
                    correct = grade(prediction, rep.get("gold"), dataset_for(rep))
                    chosen = consensus[-1] if consensus else rep
                else:
                    chosen = traces[-1]
                    prediction = None
                    correct = False
            else:
                chosen = traces[-1]
                prediction = chosen.get("prediction")
                correct = bool(chosen.get("correct"))

            n_traces = len(traces)
            tokens = sum(r.get("completion_tokens", 0) for r in traces)
            reasoning = sum(r.get("reasoning_tokens", 0) for r in traces)
            content = sum(r.get("content_tokens", 0) for r in traces)
            seconds = sum(r.get("seconds", 0) for r in traces)
            stopped = False

        questions.append({
            "id": key, "level": chosen.get("level"), "budget": chosen.get("budget"),
            "correct": correct, "prediction": prediction,
            "gold": chosen.get("gold"), "tokens": tokens, "reasoning": reasoning,
            "content": content, "seconds": seconds, "traces": n_traces,
            "stopped_early": stopped,
            "finish": chosen.get("finish_reason"),
            "answer_capped": bool(chosen.get("truncated_by_answer_cap")),
            "error": chosen.get("error"),
        })

    if not questions:
        return None

    tokens = [q["tokens"] for q in questions]
    traces = [q["traces"] for q in questions]
    by_level = collections.defaultdict(list)
    for question in questions:
        if question["level"] is not None:
            by_level[question["level"]].append(question)

    return {
        "n": len(questions),
        "accuracy": statistics.mean(q["correct"] for q in questions),
        "tok_per_query": statistics.mean(tokens),
        "tok_per_trace": statistics.mean(
            q["tokens"] / max(q["traces"], 1) for q in questions),
        "mean_traces": statistics.mean(traces),
        "mean_reasoning": statistics.mean(q["reasoning"] for q in questions),
        "mean_content": statistics.mean(q["content"] for q in questions),
        "mean_seconds": statistics.mean(q["seconds"] for q in questions),
        "early_stop_rate": (statistics.mean(q["stopped_early"] for q in questions)
                            if any(q["stopped_early"] for q in questions) else None),
        "answer_cap_rate": statistics.mean(q["answer_capped"] for q in questions),
        "errors": sum(1 for q in questions if q["error"]),
        "questions": questions,
        "by_level": {
            str(level): {
                "n": len(rows_),
                "accuracy": statistics.mean(q["correct"] for q in rows_),
                "tok_per_query": statistics.mean(q["tokens"] for q in rows_),
                "median_tokens": statistics.median(q["tokens"] for q in rows_),
                "mean_reasoning": statistics.mean(q["reasoning"] for q in rows_),
            }
            for level, rows_ in sorted(by_level.items(), key=lambda kv: kv[0])
        },
    }


def load_runs(include_smoke: bool):
    runs = []
    for folder in sorted(RESULTS.glob("*")):
        if not folder.is_dir() or folder.name == "analysis":
            continue
        # A run carrying REJECTED.md is an invalid measurement kept only as a record. It must
        # not reach the tables: the first alloc-only attempt reported a plausible 83.3% at
        # 4,430 tok/query while having measured a fixed-budget generate. See its REJECTED.md.
        if (folder / "REJECTED.md").exists():
            continue
        arms = aggregate(folder)
        if not arms:
            continue
        metadata_path = folder / "metadata.json"
        metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
        match = STAMP.match(folder.name)
        label = match.groupdict() if match else {
            "mode": metadata.get("mode", "?"), "model": metadata.get("model", "?"),
            "dataset": metadata.get("dataset", "?")}
        for arm in arms:
            if not include_smoke and arm["n"] < 16:
                continue
            runs.append({"folder": folder.name, "path": folder, "args": metadata.get("args", {}),
                         "mode": label["mode"], "model": label["model"],
                         "dataset": label["dataset"], "m": arm})
    return runs


def table(runs):
    lines = ["# Run table", "",
             "Token counts are per question. `traces` is the mean number of sampled traces.",
             "",
             "| run | mode | model | dataset | n | acc | tok/query | tok/trace | traces | "
             "reason tok | answer tok | answer-cap | early-stop |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for run in runs:
        m = run["m"]
        early = "-" if m["early_stop_rate"] is None else f"{m['early_stop_rate']:.0%}"
        lines.append(
            f"| `{run['folder']}` | {run_label(run)} | {run['model']} | {run['dataset']} | "
            f"{m['n']} | {m['accuracy']:.1%} | {m['tok_per_query']:.0f} | "
            f"{m['tok_per_trace']:.0f} | {m['mean_traces']:.1f} | "
            f"{m['mean_reasoning']:.0f} | {m['mean_content']:.0f} | "
            f"{m['answer_cap_rate']:.0%} | {early} |")
    return "\n".join(lines) + "\n"


def pareto(runs):
    groups = collections.defaultdict(list)
    for run in runs:
        groups[(run["model"], run["dataset"])].append(run)

    out = ["# Accuracy / compute trade-off", "",
           "Each block shares a model and dataset, so arms are comparable. `gap` is accuracy "
           "relative to the most accurate arm in the block; `cost` is relative to the cheapest.", ""]
    for (model, dataset), members in sorted(groups.items()):
        best_acc = max(m["m"]["accuracy"] for m in members)
        cheapest = min(m["m"]["tok_per_query"] for m in members)
        out += [f"## {model} on {dataset}", "",
                "| arm | n | accuracy | tok/query | tok/trace | traces | gap | cost |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for run in sorted(members, key=lambda m: m["m"]["tok_per_query"]):
            m = run["m"]
            name = run_label(run)
            out.append(
                f"| {name} | {m['n']} | {m['accuracy']:.1%} | {m['tok_per_query']:.0f} | "
                f"{m['tok_per_trace']:.0f} | {m['mean_traces']:.1f} | "
                f"{m['accuracy'] - best_acc:+.1%} | "
                f"{m['tok_per_query'] / cheapest if cheapest else float('nan'):.2f}x |")
        out.append("")
    return "\n".join(out) + "\n"


def run_label(run) -> str:
    """Distinguishable name for an arm.

    Required because several arms share mode+model+dataset and differ only by
    configuration: --ablate separates allocation-only from full, --stop-signal separates
    answer-consensus from step-level stopping, and --invert-length separates the calibrated
    allocator direction from the naive one. Without this the ablations collapse into one
    indistinguishable row, which defeats the point of running them.
    """
    args = run.get("args") or {}
    parts = [run["mode"]]
    budget = run["m"].get("budget_label")
    if run["mode"] == "greedy":
        # Greedy is the unbudgeted reference; printing "B=-1" reads as a real budget.
        parts.append("unbudgeted")
    elif budget and budget != "unbudgeted":
        parts.append(f"B={budget}")
    if run["mode"] == "adaptive":
        ablate = args.get("ablate")
        if ablate and ablate != "full":
            parts.append(ablate)
        if args.get("probe_budget"):
            parts.append(f"probe={args['probe_budget']}")
        if args.get("invert_length"):
            parts.append("inv")
        if args.get("stop_signal") == "consensus+entropy":
            parts.append("stepstop")
    if run["mode"] == "sc":
        parts.append(f"N={args.get('samples', '?')}")
    return " ".join(parts)


def by_level(runs):
    out = ["# Behaviour by MATH difficulty level", "",
           "Allocation should spend more compute on L5 than L1. If it does not, the estimator "
           "is not reading difficulty.", "",
           "Medians are reported next to means on purpose: hard-question token counts are "
           "right-skewed, and a single question that runs to the context limit moves a "
           "6-question mean by thousands of tokens while the median barely moves.", "",
           "| run | level | n | acc | tok/query (mean) | tok/query (median) | reasoning tok |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for run in runs:
        for level, stats in (run["m"].get("by_level") or {}).items():
            out.append(f"| {run_label(run)} {run['model']} | {level} | {stats['n']} | "
                       f"{stats['accuracy']:.0%} | {stats['tok_per_query']:.0f} | "
                       f"{stats.get('median_tokens', float('nan')):.0f} | "
                       f"{stats['mean_reasoning']:.0f} |")
    return "\n".join(out) + "\n"


def overthinking(runs):
    rows = []
    for run in runs:
        for question in run["m"]["questions"]:
            if question["error"]:
                continue
            if question["content"] > 2000 or question["answer_capped"] or question["finish"] == "length":
                rows.append({"run": run["folder"], **question})
    out = ["# Answer-channel blowup (overthinking evidence)", "",
           "When forced commitment is applied too early the model stops reasoning but does not "
           "stop generating: it pads the answer, so total cost rises instead of falling.", ""]
    if not rows:
        out.append("No qualifying generations in the current result set.")
        return "\n".join(out) + "\n"
    rows.sort(key=lambda r: -r["content"])
    out += [f"Qualifying questions: {len(rows)}", "",
            "| run | id | level | budget | reason tok | answer tok | finish | correct | gold | pred |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows[:40]:
        out.append(f"| {row['run'][:30]} | {row['id']} | {row['level']} | {row['budget']} | "
                   f"{row['reasoning']:.0f} | **{row['content']:.0f}** | {row['finish']} | "
                   f"{row['correct']} | {str(row['gold'])[:12]} | {str(row['prediction'])[:12]} |")
    ratios = [r["content"] / max(r["reasoning"], 1) for r in rows]
    out += ["", f"Median answer/reasoning token ratio: {statistics.median(ratios):.2f}"]
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-smoke", action="store_true",
                        help="include runs with fewer than 16 questions")
    args = parser.parse_args()

    runs = load_runs(args.include_smoke)
    out_dir = RESULTS / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)
    if not runs:
        print("no runs found (use --include-smoke to include small runs)")
        return

    (out_dir / "table.md").write_text(table(runs), encoding="utf-8")
    (out_dir / "pareto.md").write_text(pareto(runs), encoding="utf-8")
    (out_dir / "by_level.md").write_text(by_level(runs), encoding="utf-8")
    (out_dir / "overthinking.md").write_text(overthinking(runs), encoding="utf-8")

    print(f"runs analysed: {len(runs)}\n")
    for run in runs:
        m = run["m"]
        early = "-" if m["early_stop_rate"] is None else f"{m['early_stop_rate']:.0%}"
        print(f"  {run['mode']:<9} {run['model']:<17} {run['dataset']:<16} n={m['n']:<4} "
              f"acc={m['accuracy']:>6.1%}  tok/q={m['tok_per_query']:>7.0f}  "
              f"tok/trace={m['tok_per_trace']:>6.0f}  traces={m['mean_traces']:.1f}  early={early}")
    print(f"\nwrote {out_dir}/{{table,pareto,by_level,overthinking}}.md")


if __name__ == "__main__":
    main()
