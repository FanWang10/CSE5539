#!/usr/bin/env python3
"""Comprehensive results table: models, datasets, arms, and full token accounting.

This is the deliverable summary. It answers, for every run:

  * which model, and exactly which weights (file, quantization, size on disk)
  * which dataset, how many questions, and how they were selected
  * which arm, how many traces, and how long each generation ran
  * generated tokens split into reasoning versus answer, since a thinking cap can move
    tokens between the two channels rather than removing them
  * the reference published score where one exists, with the caveat that our conditions differ

Token accounting is deliberately reported per query AND per trace. A per-query total across
arms that sample different numbers of traces compares different amounts of work; per-trace
normalises it. Both are printed so neither reading is available by accident.

    python -u scripts/full_table.py
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze  # noqa: E402
import run_index  # noqa: E402

# Published reference scores, from each model's card. Conditions differ from ours (see caveats).
PUBLISHED = {
    ("r1-distill-7b", "math500"): 92.8,
    ("r1-distill-7b", "aime2024"): 55.5,
    ("r1-distill-1.5b", "math500"): 83.9,
    ("r1-distill-1.5b", "aime2024"): 28.9,
}

DATASET_NOTES = {
    "math500": "500 problems, graded levels 1-5; we sample 30 stratified across levels",
    "aime2024": "30 problems, integer answers; all 30 run",
    "amc23": "40 problems; all run",
    "gsm8k": "1,319 test problems",
}

# Why our numbers are not directly comparable to the published ones.
CAVEATS = [
    "weights are a Q4_K_M GGUF; the published figures are unquantized bf16",
    "context window is 16,384 tokens; the published evaluation uses 32,768",
    "we report one greedy trace; published pass@1 averages 64 responses per query",
    "our grader is conservative (see audit_grading.py): it undercounts by about 1 point",
]


def model_provenance(model: str):
    """The exact weights behind a model key, so the table is reproducible."""
    try:
        spec = __import__("models").spec(model)
    except Exception:
        return {}
    path = spec["path"]
    return {
        "key": model,
        "file": path.name,
        "size_gb": round(path.stat().st_size / 1e9, 2) if path.exists() else None,
        "quantization": "Q4_K_M" if "Q4_K_M" in path.name else (
            "Q3_K_L" if "Q3_K_L" in path.name else path.name.rsplit("-", 2)[-2] if "-" in path.name else "?"),
        "ctx": spec["ctx"],
        "kv_cache": spec["kv"],
        "vram_mb": spec.get("vram_mb"),
        "tok_per_sec": spec.get("tokens_per_sec") or spec.get("tok_per_sec"),
    }


def arm_rows(include_incomplete: bool = False):
    """One row per arm, with the full token breakdown averaged per question.

    Incomplete runs are excluded by default. A run killed part-way through has few questions
    by construction, and which questions finished first is not random - an interrupted
    adaptive arm had reached 28 of 30 because the two slowest were the two hardest Level 5
    items, so its partial accuracy read 89.3% against 80.0% complete. Reporting that as an
    arm would overstate the method, so completeness is checked rather than assumed.
    """
    out, skipped = [], []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        args = meta.get("args") or {}
        # aggregate() returns None for a run with no completed questions yet, which is normal
        # while an experiment is in flight.
        arms = analyze.aggregate(folder) or []
        if not arms:
            continue
        complete = (folder / "summary.json").exists()
        if not complete and not include_incomplete:
            for arm in arms:
                skipped.append((folder.name, arm.get("budget_label"), arm["n"], arm["accuracy"]))
            continue
        for arm in arms:
            questions = arm.get("questions") or []
            def mean(key):
                vals = [q.get(key) or 0 for q in questions]
                return statistics.mean(vals) if vals else 0.0
            out.append({
                "folder": folder.name,
                "model": meta.get("model"),
                "dataset": meta.get("dataset"),
                "mode": meta.get("mode"),
                "ablate": args.get("ablate"),
                "probe_budget": args.get("probe_budget"),
                "label": analyze.run_label({
                    "mode": meta.get("mode"), "args": args,
                    "m": {"budget_label": arm.get("budget_label")},
                }),
                "n": arm["n"],
                "accuracy": arm["accuracy"],
                "traces": arm["mean_traces"],
                "tok_per_query": arm["tok_per_query"],
                "tok_per_trace": arm["tok_per_trace"],
                "reasoning_per_query": mean("reasoning"),
                "answer_per_query": mean("content"),
                "answer_cap_rate": arm.get("answer_cap_rate") or 0.0,
                "early_stop_rate": arm.get("early_stop_rate") or 0.0,
                "budgets_used": arm.get("budgets_used"),
            })
    return out, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "analysis" / "FULL_TABLE.md")
    args = parser.parse_args()

    rows, skipped = arm_rows(include_incomplete=False)
    if skipped:
        print("excluded (incomplete run, not a valid arm):")
        for name, label, n, acc in skipped:
            print(f"  {name}  {label}  n={n}  acc={acc:.1%}")
    if not rows:
        print("no arms recorded")
        return

    lines = ["# Complete Results Table", "",
             "*Generated by `scripts/full_table.py`. All token figures are per question unless "
             "stated otherwise. Re-run after new experiments.*", "",
             "## Models", "",
             "| model key | weights file | size | quant | ctx | KV cache | VRAM | speed |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]

    seen_models = []
    for row in rows:
        if row["model"] not in seen_models:
            seen_models.append(row["model"])
    for model in seen_models:
        p = model_provenance(model)
        if not p:
            lines.append(f"| {model} | — | — | — | — | — | — | — |")
            continue
        lines.append(
            f"| `{model}` | {p['file']} | {p['size_gb']} GB | {p['quantization']} | "
            f"{p['ctx']:,} | {p['kv_cache']} | {p['vram_mb'] and f'{p["vram_mb"]:,} MB' or '—'} | "
            f"{p['tok_per_sec'] or '—'} tok/s |")

    lines += ["", "**Reference scores (published, from each model card):**", "",
              "| model | MATH-500 pass@1 | AIME 2024 pass@1 |", "| --- | --- | --- |",
              "| DeepSeek-R1-Distill-Qwen-7B | 92.8 | 55.5 |",
              "| DeepSeek-R1-Distill-Qwen-1.5B | 83.9 | 28.9 |", "",
              "These are **not** like-for-like with our numbers:", ""]
    for caveat in CAVEATS:
        lines.append(f"- {caveat}")

    # One section per model+dataset.
    groups = {}
    for row in rows:
        groups.setdefault((row["model"], row["dataset"]), []).append(row)

    for (model, dataset), members in sorted(groups.items()):
        lines += ["", f"## {model} on {dataset}", "",
                  f"*{DATASET_NOTES.get(dataset, '')}*", "",
                  "| arm | n | accuracy | traces | tok/query | tok/trace | reasoning/q | "
                  "answer/q | answer-cap | early-stop |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in sorted(members, key=lambda r: r["tok_per_query"]):
            lines.append(
                f"| {row['label']} | {row['n']} | {row['accuracy']:.1%} | {row['traces']:.1f} | "
                f"{row['tok_per_query']:,.0f} | {row['tok_per_trace']:,.0f} | "
                f"{row['reasoning_per_query']:,.0f} | {row['answer_per_query']:,.0f} | "
                f"{row['answer_cap_rate']:.0%} | "
                f"{row['early_stop_rate'] and f'{row["early_stop_rate"]:.0%}' or '—'} |")

        published = PUBLISHED.get((model, dataset))
        if published:
            single = [r for r in members if r["traces"] <= 1.05]
            if single:
                best = max(single, key=lambda r: r["accuracy"])
                gap = best["accuracy"] * 100 - published
                lines += ["", f"**Against the published {published} pass@1:** best single trace is "
                              f"{best['accuracy']:.1%} ({best['label']}), a gap of "
                              f"**{gap:+.1f} points**."]

    # Token accounting in full.
    lines += ["", "## Token accounting", "",
              "Per query, so these are the deployment-relevant numbers. `tok/trace` divides by "
              "the number of traces drawn, which is the only fair way to compare a single-trace "
              "arm against a 4-trace self-consistency arm.", "",
              "| model | dataset | arm | total/q | reasoning/q | answer/q | answer share |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in sorted(rows, key=lambda r: (r["model"], r["dataset"], r["tok_per_query"])):
        total = row["tok_per_query"] or 1
        share = row["answer_per_query"] / total if total else 0
        lines.append(f"| {row['model']} | {row['dataset']} | {row['label']} | "
                     f"{row['tok_per_query']:,.0f} | {row['reasoning_per_query']:,.0f} | "
                     f"{row['answer_per_query']:,.0f} | {share:.0%} |")

    lines += ["", "**Answer share is the column to watch.** A thinking cap that reduces reasoning "
                  "while raising the answer share has relocated tokens rather than removed them.",
              ]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    print(f"  {len(rows)} arms across {len(groups)} model/dataset settings")

    out_json = ROOT / "results" / "analysis" / "full_table.json"
    out_json.write_text(json.dumps({"arms": rows, "published": {
        f"{k[0]}|{k[1]}": v for k, v in PUBLISHED.items()},
        "caveats": CAVEATS}, indent=2) + "\n")
    print(f"wrote {out_json}")


if __name__ == "__main__":
    main()
