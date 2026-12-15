"""Is the mid-report's "answer tokens inflate 5-28x" claim actually ours?

The .tex asserts it; docs/paper/main.md does not state it. Either the paper is missing a measured quantity or
the .tex is quoting something we never computed. This recomputes the factor per arm so the claim can be kept,
corrected, or dropped on evidence.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

CAP, SEED, TEMP = 40000, 7781, 0.6

print(f"  {'model':<14}{'arm':<10}{'B':>7}{'answer unbud':>14}{'answer capped':>15}{'inflation':>11}")
print("  " + "-" * 72)

for model in ("r1-distill-7b", "qwen3-4b", "qwen3.1-1.5b", "r1-distill-1.5b", "qwen3.8-27b"):
    base = None
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        a = m.get("args") or {}
        if (m.get("model") != model or m.get("dataset") != "math500"
                or a.get("answer_cap") != CAP or a.get("seed") != SEED
                or a.get("temperature") != TEMP):
            continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if m.get("mode") == "greedy":
            base = statistics.mean(r.get("content_tokens") or 0 for r in rows)
        elif m.get("mode") == "fixed":
            for b in {r.get("budget") for r in rows}:
                sub = [r for r in rows if r.get("budget") == b]
                if len(sub) >= 100:
                    arms[int(b)] = statistics.mean(r.get("content_tokens") or 0 for r in sub)
    if base is None or not arms:
        continue
    for b in sorted(arms):
        print(f"  {model:<14}{'fixed':<10}{b:>7}{base:>14,.0f}{arms[b]:>15,.0f}"
              f"{arms[b] / base if base else float('nan'):>10.1f}x")

print("""
  The claim in the .tex is "ours inflate 5-28x". Read the table above: the range is real only if some arm
  reaches 28x. If no arm does, the figure belongs to a different computation (or to the answer-SHARE
  arithmetic, which is not an inflation factor) and must not be quoted as an inflation factor.""")
