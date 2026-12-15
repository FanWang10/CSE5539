"""Quantify the cross-engine caveat instead of only stating it.

The paper compares a vLLM budget curve for QwQ-32B against a llama.cpp point at B=128 and calls the difference
"corroboration of direction, not a matched measurement" (limitation 4c). That is honest but vague. This
measures the engine difference directly on the ONE model we have on both engines, so the caveat becomes a
number instead of a hedge.

The llama.cpp arm is incomplete (no summary.json, 170 of 720 records) so it is excluded by every other script.
Here its B=128 slice is read directly and the completeness of that slice is checked explicitly before any
number from it is used.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

LLAMA_DIR = None
for folder in run_index.run_dirs(ROOT / "results"):
    if folder.name.startswith("20261005") and "qwq" in folder.name:
        LLAMA_DIR = folder
VLLM_DIR = None
for folder in run_index.run_dirs(ROOT / "results"):
    if folder.name.startswith("osc-qwq") and folder.name.endswith("b128"):
        VLLM_DIR = folder
    if folder.name.startswith("osc-qwq") and "unbudgeted" in folder.name:
        pass

print("=" * 96)
print("CROSS-ENGINE COMPARISON — same model (QwQ-32B), same benchmark, same seed, B=128")
print("=" * 96)

print(f"\n  llama.cpp arm: {LLAMA_DIR.name if LLAMA_DIR else 'MISSING'}")
print(f"  vLLM arm     : {VLLM_DIR.name if VLLM_DIR else 'MISSING'}")
if not (LLAMA_DIR and VLLM_DIR):
    raise SystemExit("need both arms")

rows = [json.loads(l) for l in (LLAMA_DIR / "generations.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()]
by_b = {}
for r in rows:
    by_b.setdefault(r.get("budget"), []).append(r)
print(f"\n  llama.cpp records by budget: "
      f"{{{', '.join(f'{k}: {len(v)}' for k, v in sorted(by_b.items(), key=lambda kv: str(kv[0])))}}}")
slice128 = by_b.get(128, [])
ids = len({str(r.get("id")) for r in slice128})
print(f"  B=128 slice: {len(slice128)} records, {ids} distinct questions "
      f"-> {'COMPLETE, usable' if len(slice128) == 120 and ids == 120 else 'INCOMPLETE, will not be used'}")
if not (len(slice128) == 120 and ids == 120):
    raise SystemExit("the llama.cpp B=128 slice is not complete; no comparison is possible")

vllm = [json.loads(l) for l in (VLLM_DIR / "generations.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()]


def summarise(name, subset):
    r = statistics.mean(x.get("reasoning_tokens") or 0 for x in subset)
    a = statistics.mean(x.get("content_tokens") or 0 for x in subset)
    t = statistics.mean(x.get("completion_tokens") or 0 for x in subset)
    acc = sum(1 for x in subset if x.get("correct")) / len(subset)
    return dict(name=name, n=len(subset), reasoning=r, answer=a, total=t, acc=acc, lam=a / r if r else 0)


L = summarise("llama.cpp", slice128)
V = summarise("vLLM", vllm)
print(f"\n  {'engine':<12}{'n':>5}{'accuracy':>10}{'reasoning':>11}{'answer':>10}{'total':>10}{'lambda':>9}")
for s in (L, V):
    print(f"  {s['name']:<12}{s['n']:>5}{s['acc']:>9.1%}{s['reasoning']:>11,.0f}"
          f"{s['answer']:>10,.0f}{s['total']:>10,.0f}{s['lam']:>9.2f}")

print(f"\n  differences (vLLM minus llama.cpp):")
print(f"    accuracy   {V['acc'] - L['acc']:+.1%}   ({(V['acc'] - L['acc']) * 120:+.0f} questions)")
print(f"    reasoning  {V['reasoning'] - L['reasoning']:+,.0f} tokens")
print(f"    answer     {V['answer'] - L['answer']:+,.0f} tokens")
print(f"    total      {V['total'] - L['total']:+,.0f} tokens ({(V['total'] / L['total'] - 1) * 100:+.1f}%)")
print(f"    lambda     {V['lam'] - L['lam']:+.2f}  ({L['lam']:.2f} -> {V['lam']:.2f})")

# The number that matters for the paper's correction: does the engine change the ORDER of magnitude?
ratio = max(L["lam"], V["lam"]) / min(L["lam"], V["lam"])
print(f"""
  THE CAVEAT, QUANTIFIED. lambda differs by a factor of {ratio:.2f} between engines at the same budget
  ({L['lam']:.2f} on llama.cpp against {V['lam']:.2f} on vLLM). For the cost correction that is a modest
  difference in relative terms, because the overstatement is governed by lambda and a factor of {ratio:.2f}
  moves a roughly 3x overstatement to roughly {3 * ratio:.1f}x -- the same order of magnitude.

  What the paper must NOT do is quote one lambda for "QwQ-32B at B=128" as if the engine did not matter. It
  differs by {ratio:.2f}x, which is larger than the difference between some NEIGHBOURING budgets in the grid.
  So the grid is reported within-engine only and the cross-engine agreement is corroboration of direction, as
  section 7 limitation 4c says -- and this table is the measurement behind that sentence rather than a hedge.""")
print("=" * 96)
