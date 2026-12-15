"""Final evidence for objective item 2: the QwQ grid is complete at n=120 on every point."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

complete = 0
for folder in sorted(run_index.run_dirs(ROOT / "results")):
    if not folder.name.startswith("osc-qwq"):
        continue
    gp, mp, sp = folder / "generations.jsonl", folder / "metadata.json", folder / "summary.json"
    if not (gp.exists() and mp.exists()):
        continue
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    m = json.loads(mp.read_text(encoding="utf-8"))
    a = m.get("args") or {}
    label = "unbudgeted" if m.get("mode") == "greedy" else (a.get("budgets") or "?")
    acc = sum(1 for r in rows if r.get("correct")) / len(rows) if rows else 0
    done = sp.exists() and len(rows) == 120
    if done:
        complete += 1
    print(f"  {label:>12}  n={len(rows):>3}  acc={acc:>6.1%}  summary={'yes' if sp.exists() else 'NO'}"
          f"  {'COMPLETE' if done else 'incomplete'}")

print(f"\n  complete arms at n=120: {complete}  (6 budgets + 1 unbudgeted reference expected)")
