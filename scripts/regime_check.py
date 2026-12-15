"""Live mechanism check for a self-consistency arm: does the thinking cap actually bind?"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
frag = sys.argv[1] if len(sys.argv) > 1 else "sc_qwen3-4b"
# Only consider runs that HAVE records. A just-launched arm appears as a directory with a
# metadata.json but no generations.jsonl, and picking it would raise FileNotFoundError and take
# down the check for the arms that do have data - which is how this failed once.
ds = sorted([d for d in (ROOT / "results").glob(f"*{frag}*")
             if d.is_dir() and (d / "generations.jsonl").exists()], key=lambda d: d.name)
if not ds:
    print(f"no run with records matching {frag}")
    raise SystemExit(1)
d = ds[-1]
meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
budget = (meta.get("args") or {}).get("budget")
rows = [json.loads(l) for l in (d / "generations.jsonl").read_text(
    encoding="utf-8").splitlines() if l.strip()]
r = [x.get("reasoning_tokens") or 0 for x in rows]
a = [x.get("content_tokens") or 0 for x in rows]
q = {str(x["id"]) for x in rows}
print(f"{d.name}")
print(f"  traces={len(rows)}  questions={len(q)}  thinking budget={budget}")
print(f"  reasoning/trace : mean {statistics.mean(r):>7.0f}  min {min(r):>6}  max {max(r):>7}")
print(f"  answer/trace    : mean {statistics.mean(a):>7.0f}  min {min(a):>6}  max {max(a):>7}")
total = sum(r) + sum(a)
print(f"  answer share    : {sum(a) / total:.1%}")
at_cap = sum(1 for x in r if budget and x >= budget * 0.98)
print(f"  traces AT the budget: {at_cap}/{len(r)} = {at_cap / len(r):.1%}")
if at_cap / len(r) > 0.8:
    print("  -> the budget binds the THINKING channel, and the answer channel is unbounded")
    print("     so total cost is set by the model's behaviour after the cap, not by the cap.")
else:
    print("  -> the budget is NOT binding on most traces; this arm is not in the tight regime.")
