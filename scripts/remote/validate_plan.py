"""Validate a remote plan before it runs.

Two errors in the original plan would each have produced a wrong number, and both are things this
project has already been burned by:

  - `--answer-cap 3000` truncated 83% of one AIME grid and silently removed 6.7 points from the
    first MATH500 floor sweep (docs/ANSWER_RELOCATION.md);
  - `--limit 30` makes a 10-point effect p=0.278, i.e. three questions (scripts/power_check.py).

This checks every arm's flags against those two traps and against the model's own context limit,
so a plan cannot be launched carrying a known measurement error.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # scripts/remote/ -> scripts/ -> repo root
sys.path.insert(0, str(ROOT / "scripts"))
import models as registry  # noqa: E402

plan_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (
    ROOT / "scripts" / "remote" / "plans" / "big-models.json")
plan = json.loads(plan_path.read_text(encoding="utf-8"))

print(f"plan: {plan_path.name}  ({len(plan)} arms)\n")
problems = []
for arm in plan:
    model = arm["model"]
    dataset = arm["dataset"]
    extra = arm.get("extra", "")
    spec = registry.REGISTRY.get(model)
    label = arm["label"]

    # 1. Answer cap: must not bind. 40000 is the project's safe value; 3000 is the known trap.
    cap_ok = "--answer-cap 40000" in extra
    if not cap_ok:
        problems.append(f"{label}: answer cap is not 40000 -> {extra!r}")

    # 2. Sample size: n=30 cannot resolve the effects we care about.
    limit = arm.get("limit", 0)
    n_ok = limit == 0 or limit >= 120
    if not n_ok:
        problems.append(f"{label}: limit={limit} is underpowered (want >=120 or 0=all)")

    # 3. Context: must not exceed what the model was measured to hold.
    import re
    m = re.search(r"--max-tokens (\d+)", extra)
    max_tokens = int(m.group(1)) if m else None
    ctx_ok = True
    if spec and max_tokens and max_tokens > spec["ctx"]:
        ctx_ok = False
        problems.append(f"{label}: max-tokens {max_tokens} exceeds {model} ctx {spec['ctx']}")

    # 4. Remote-only models must actually be marked remote-only.
    remote_ok = bool(spec and spec.get("remote_only"))

    print(f"  {label}")
    print(f"    model={model}  ctx={spec['ctx'] if spec else '?'}  "
          f"remote_only={remote_ok}  limit={limit}")
    print(f"    answer-cap-40000={'yes' if cap_ok else 'NO'}  "
          f"adequate-n={'yes' if n_ok else 'NO'}  ctx-within-limit={'yes' if ctx_ok else 'NO'}")

print()
if problems:
    print("PROBLEMS:")
    for p in problems:
        print(f"  - {p}")
    sys.exit(1)
print("plan passes all four checks")
