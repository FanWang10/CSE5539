#!/usr/bin/env python3
"""Tables for the final-report grid (client-side budgets, MATH500, 120 questions per budget).

Reads results/final-{force,cap,unbudgeted}-<model>-math500 and results/mech-*-<model>-math500 and
prints markdown: one row per (arm, budget), then paired comparisons on the same questions with an
exact McNemar test (two-sided binomial on the discordant pairs).

    python scripts/final_grid_report.py              # all models found
    python scripts/final_grid_report.py r1-7b
"""

from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
MODELS = {"r1-7b": "R1-Distill-Qwen-7B", "qwen3-4b": "Qwen3-4B"}
MECH = ("boundary", "exit-qwen", "exit-plain", "anscap512", "anscap8192")


def load(path: Path) -> list[dict]:
    file = path / "generations.jsonl"
    if not file.exists():
        return []
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows


def by_budget(rows: list[dict]) -> dict:
    out = {}
    for r in rows:
        out.setdefault(r.get("budget"), []).append(r)
    return out


def mean(rows, key):
    return sum(r.get(key) or 0 for r in rows) / len(rows) if rows else float("nan")


def mcnemar(a: dict, b: dict):
    """a, b: id -> correct. Returns (n, acc diff b-a in points, b_only, a_only, p)."""
    ids = sorted(set(a) & set(b))
    a_only = sum(1 for i in ids if a[i] and not b[i])
    b_only = sum(1 for i in ids if b[i] and not a[i])
    n = a_only + b_only
    k = min(a_only, b_only)
    p = min(1.0, 2 * sum(comb(n, j) for j in range(k + 1)) / 2 ** n) if n else 1.0
    diff = 100 * (sum(b[i] for i in ids) - sum(a[i] for i in ids)) / len(ids) if ids else float("nan")
    return len(ids), diff, b_only, a_only, p


def row(name, budget, rows):
    ok = [r for r in rows if not r.get("error")]
    n = len(ok)
    err = len(rows) - n
    think = mean(ok, "reasoning_tokens")
    ans = mean(ok, "content_tokens")
    hit = sum(r.get("think_end") == "budget" for r in ok) / n if n else 0
    return (f"| {name} | {budget if budget is not None else '—'} | {n}{f' (+{err} err)' if err else ''} "
            f"| {100 * mean(ok, 'correct'):.1f} | {think:,.0f} | {ans:,.0f} | {ans / think if think else 0:.2f} "
            f"| {100 * hit:.0f}% | {mean(ok, 'waits'):.2f} | {sum(bool(r.get('answer_truncated')) for r in ok)} "
            f"| {sum(bool(r.get('empty_answer')) for r in ok)} |")


def correct_map(rows):
    return {r["id"]: bool(r["correct"]) for r in rows if not r.get("error")}


def report(model: str):
    arms = {"force": load(RESULTS / f"final-force-{model}-math500"),
            "cap": load(RESULTS / f"final-cap-{model}-math500"),
            "unbudgeted": load(RESULTS / f"final-unbudgeted-{model}-math500")}
    for m in MECH:
        arms[f"cap+{m}"] = load(RESULTS / f"mech-{m}-{model}-math500")
    if not any(arms.values()):
        return
    print(f"\n## {MODELS.get(model, model)}\n")
    print("| arm | B | n | acc % | think | answer | answer/think | hit budget | waits | ans. truncated | empty |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for name, rows in arms.items():
        for budget, rs in sorted(by_budget(rows).items(), key=lambda kv: kv[0] or 10**9):
            print(row(name, None if name == "unbudgeted" else budget, rs))

    print("\nPaired on the same questions (exact McNemar). Δ = second minus first, in points; "
          "+/− = questions only the second / only the first got right.\n")
    print("| comparison | B | n | Δ acc | + | − | p |")
    print("|---|---|---|---|---|---|---|")
    force, cap = by_budget(arms["force"]), by_budget(arms["cap"])
    unb = correct_map(arms["unbudgeted"])
    for b in sorted(set(force) & set(cap)):
        n, d, plus, minus, p = mcnemar(correct_map(cap[b]), correct_map(force[b]))
        print(f"| cap → force | {b} | {n} | {d:+.1f} | {plus} | {minus} | {p:.3f} |")
    for name in [k for k in arms if k.startswith("cap+")]:
        for b, rs in sorted(by_budget(arms[name]).items()):
            if b in cap:
                n, d, plus, minus, p = mcnemar(correct_map(cap[b]), correct_map(rs))
                print(f"| cap → {name} | {b} | {n} | {d:+.1f} | {plus} | {minus} | {p:.3f} |")
    if unb:
        for label, grid in (("force", force), ("cap", cap)):
            for b in sorted(grid):
                n, d, plus, minus, p = mcnemar(unb, correct_map(grid[b]))
                print(f"| unbudgeted → {label} | {b} | {n} | {d:+.1f} | {plus} | {minus} | {p:.3f} |")


if __name__ == "__main__":
    for key in (sys.argv[1:] or list(MODELS)):
        report(key)
