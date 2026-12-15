"""Which (model, budget) keys have MORE THAN ONE matched arm?

A selector that pools all matching arms silently averages replicate runs. That is sometimes right and sometimes
the exact hazard §8 lists, so the set of affected keys needs to be known rather than assumed.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

CAP, SEED, TEMP = 40000, 7781, 0.6
keys = defaultdict(list)

for folder in sorted(run_index.run_dirs(ROOT / "results")):
    if folder.name.startswith("osc-"):
        continue
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    a = m.get("args") or {}
    if a.get("answer_cap") != CAP or a.get("seed") != SEED or a.get("temperature") != TEMP:
        continue
    if m.get("mode") not in ("fixed", "greedy"):
        continue
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    budgets = sorted({r.get("budget") for r in rows if r.get("budget") is not None})
    for b in budgets:
        n = sum(1 for r in rows if r.get("budget") == b)
        if n >= 40:
            keys[(m.get("model"), m.get("dataset"), int(b))].append(folder.name)

dups = {k: v for k, v in keys.items() if len(v) > 1}
print(f"  matched keys: {len(keys)}   keys with duplicate arms: {len(dups)}\n")
for k, v in sorted(dups.items()):
    print(f"  {k[0]} / {k[1]} / B={k[2]}  -> {len(v)} arms")
    for name in v:
        print(f"      {name}")
