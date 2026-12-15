"""Assemble the check-in's baseline table from the per-question records.

The check-in has to show PRELIMINARY RESULTS AND BASELINES, and the three baselines the proposal committed to
are greedy decoding, a fixed thinking budget, and fixed-step self-consistency. This prints a single table with
all three, matched on model / dataset / seed / temperature / answer cap, so the numbers in the report are
emitted from the records rather than retyped.

    python -u scripts/checkin_baselines.py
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


def load(model, dataset="math500"):
    """{(mode, budget): info} for llama.cpp arms matched on cap/seed/temperature."""
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        if a.get("answer_cap") != CAP or a.get("seed") != SEED or a.get("temperature") != TEMP:
            continue
        mode = m.get("mode")
        if mode not in ("greedy", "fixed", "sc"):
            continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        by_b = {}
        for r in rows:
            b = r.get("budget")
            if b is None:
                continue
            by_b.setdefault(int(b), []).append(r)
        for b, sub in by_b.items():
            ids = len({str(r.get("id")) for r in sub})
            if ids < 100:
                continue
            # For a multi-sample sc arm, accuracy is the per-question majority vote if the record carries
            # one; otherwise fall back to the per-trace rate and label it as such.
            acc_trace = sum(1 for r in sub if r.get("correct")) / len(sub)
            arms[(mode, b)] = dict(
                n_traces=len(sub), n_q=ids, acc=acc_trace,
                reasoning=statistics.mean(r.get("reasoning_tokens") or 0 for r in sub),
                answer=statistics.mean(r.get("content_tokens") or 0 for r in sub),
                total=statistics.mean(r.get("completion_tokens") or 0 for r in sub),
            )
    return arms


def show(model, label):
    arms = load(model)
    if not arms:
        print(f"\n  {model}: no matched arms")
        return
    print(f"\n  {model}  ({label})")
    print(f"    {'baseline':<26}{'budget':>8}{'n_q':>6}{'samp/q':>7}{'acc':>8}"
          f"{'tok/trace':>11}{'tok/query':>11}{'reason':>8}")
    for (mode, b) in sorted(arms, key=lambda k: (k[0], k[1])):
        v = arms[(mode, b)]
        name = {"greedy": "greedy (unbudgeted)", "fixed": "fixed thinking budget",
                "sc": "self-consistency (majority)"}[mode]
        # COST PER QUERY, NOT PER TRACE. A self-consistency arm averages 4 traces per question and majority
        # voting needs all of them, so its cost to the user is samples/trace x tok/trace. The first version of
        # this table printed only the per-trace mean, which makes SC look free relative to a single budgeted
        # run -- precisely the accounting mistake this project is about.
        samp = v["n_traces"] / v["n_q"]
        per_query = v["total"] * samp
        print(f"    {name:<26}{b:>8}{v['n_q']:>6}{samp:>7.0f}{v['acc']:>7.1%}"
              f"{v['total']:>11,.0f}{per_query:>11,.0f}{v['reasoning']:>8,.0f}")


print("=" * 96)
print("BASELINES COMMITTED TO IN THE PROPOSAL — greed, fixed budget, fixed-step self-consistency")
print("=" * 96)
print(f"  matched on Math500 / seed {SEED} / T={TEMP} / answer cap {CAP}; llama.cpp arms only")

for model, label in (("r1-distill-7b", "primary subject"), ("qwen3-4b", "second family")):
    show(model, label)

print(f"""
{'=' * 96}
READING THE TABLE

  'greedy' is the unbudgeted reference; 'fixed thinking budget' is the proposal's direct same-axis competitor;
  'self-consistency' is the proposal's third baseline, N samples per question at a shared cap.

  For a self-consistency arm the accuracy column is the PER-TRACE rate, not the majority-vote rate, because
  that is what the records carry per trace. Any majority-vote figure quoted in the report must say so.
""")
print("=" * 96)
