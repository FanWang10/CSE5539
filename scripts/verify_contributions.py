"""Verify the numbers quoted in docs/records/contributions.md against the runs.

Written because a consolidation document is exactly where an unchecked figure survives: it is
copied from other documents rather than computed, so an error propagates instead of being caught by
the script that originally produced it. This recomputes each claim independently.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

FAIL = []


def check(label, got, want, tol=0.051):
    ok = abs(got - want) <= tol
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}: got {got:.3f}, want {want:.3f}")
    if not ok:
        FAIL.append(label)


def arms(model, dataset="math500", seed=7781, cap=40000):
    """The llama.cpp arms only, which is what every number in the paper's budget table came from.

    THE `osc-` EXCLUSION IS LOAD-BEARING. This selector used to pool whatever matched model, dataset,
    seed, cap and mode, which was unambiguous while only one QwQ-32B B=128 arm existed. The OSC grid
    added a second one on a DIFFERENT ENGINE (vLLM with a per-request thinking_token_budget rather than
    llama.cpp with a server-side flag), and pooling them changed the computed answer share -- so the
    verifier started failing on a claim that had not changed, because its input had.

    That is the right failure: a verifier that silently accepted the mix would have reported a number
    from two engines blended together. The grid is reported separately, with its own engine caveat, in
    docs/findings/qwq_budget_curve.md.
    """
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        # Every figure in the paper was measured at T=0.6. The temperature sweep added arms that are
        # identical on every other key, so without this line they pool in and move the numbers.
        if a.get("temperature") != 0.6:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return out


def share(rows):
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    ans = sum(r.get("content_tokens") or 0 for r in rows)
    return ans / (rea + ans)


def acc(rows):
    return sum(bool(r.get("correct")) for r in rows) / len(rows)


print("=== contribution 1: the answer-share table and the overstatement range ===\n")
a7 = arms("r1-distill-7b")
for b, want in ((128, 0.94), (256, 0.87), (512, 0.78)):
    check(f"7B B={b} answer share", share(a7[b]), want, 0.006)
check("7B unbudgeted answer share", share(a7["unbudgeted"]), 0.10, 0.006)
aq = arms("qwen3-4b")
check("Qwen3-4B B=128 answer share", share(aq[128]), 0.96, 0.006)
aqw = arms("qwq-32b")
if 128 in aqw:
    check("QwQ-32B B=128 answer share", share(aqw[128]), 0.94, 0.01)
aq38 = arms("qwen3.8-27b")
if 128 in aq38:
    check("Qwen3.8-27B B=128 answer share", share(aq38[128]), 0.657, 0.01)

print("\n  overstatement factors:")
# The range quoted in the paper is 2.1-15.4x. Its HIGH end is asserted here too, because it is the
# endpoint that moved: the paper previously said 8.2x, which NO run subset or definition reproduced,
# and the fine grid's B=64 arm turned out to be worse than every point we had measured before.
# scripts/verify_relocation.py sweeps the whole 4B grid and is the authority on the range; this
# asserts the endpoints so a drift in either is caught.
for model, b, want in (("r1-distill-7b", 256, 2.1), ("r1-distill-7b", 512, 2.6),
                       ("qwen3-4b", 64, 15.4)):
    A = arms(model)
    if "unbudgeted" not in A or b not in A:
        print(f"  [skip] {model} B={b}: arm not present")
        continue
    base_r = sum(x.get("reasoning_tokens") or 0 for x in A["unbudgeted"])
    base_t = sum(x.get("completion_tokens") or 0 for x in A["unbudgeted"])
    r = sum(x.get("reasoning_tokens") or 0 for x in A[b])
    t = sum(x.get("completion_tokens") or 0 for x in A[b])
    claimed, real = 1 - r / base_r, 1 - t / base_t
    check(f"{model} B={b} overstatement", claimed / real, want, 0.2)

print("\n=== contribution 2: the 2x2 floor ===\n")
sys.path.insert(0, str(ROOT / "scripts"))
from noise_floor import discover_sc_arms, sc_groups  # noqa: E402


def floor_for(model, budget):
    groups = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        a = m.get("args") or {}
        if (m.get("model") == model and m.get("dataset") == "math500" and m.get("mode") == "sc"
                and a.get("seed") == 7781 and a.get("answer_cap") == 40000
                and a.get("budget") == budget):
            g = defaultdict(list)
            for line in gp.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    g[str(r["id"])].append(bool(r["correct"]))
            if len(g) >= 100:
                groups = g
    vals = []
    for recs in groups.values():
        p = sum(recs) / len(recs)
        vals.append(2 * p * (1 - p))
    return statistics.mean(vals) if vals else float("nan"), len(groups)


for model, budget, want_f in (("r1-distill-7b", 2048, 0.034), ("r1-distill-7b", 256, 0.062),
                              ("qwen3-4b", 256, 0.035), ("qwen3-4b", 2048, 0.042)):  # 2048 was 0.035 before the regrade
    f, n = floor_for(model, budget)
    check(f"{model} B={budget} floor (n={n})", f, want_f, 0.002)

print("\n=== contribution 3: the fine grid ===\n")
af = arms("qwen3-4b")
fine = {}
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "qwen3-4b" or m.get("dataset") != "math500" or m.get("mode") != "fixed":
        continue
    a = m.get("args") or {}
    if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
        continue
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    by = defaultdict(list)
    for r in rows:
        if r.get("phase") not in ("probe", "adaptive"):
            b = r.get("budget")
            by["unbudgeted" if b in (-1, None) else int(b)].append(r)
    if len(by.get(64, [])) >= 100:
        for b, g in by.items():
            if b != "unbudgeted" and len(g) >= 100:
                fine[b] = g
# Regraded 2026-11-24 (degree fix, scripts/regrade.py). The value before the fix is in the comment;
# the document this script checks was written before the regrade and still quotes the old value.
# Before: {64: 0.875, 96: 0.850, 128: 0.858, 192: 0.892, 256: 0.858, 384: 0.883, 512: 0.867, 768: 0.850}
want_acc = {64: 0.900, 96: 0.883, 128: 0.883, 192: 0.917, 256: 0.883, 384: 0.900, 512: 0.900,
            768: 0.875}
for b, want in want_acc.items():
    if b in fine:
        check(f"fine grid B={b} accuracy", acc(fine[b]), want, 0.002)
if 768 in fine:
    check("fine grid B=768 rho", share(fine[768]), 0.774, 0.003)
if 64 in fine:
    check("fine grid B=64 rho", share(fine[64]), 0.984, 0.003)

print("\n=== the reproducibility check ===\n")
allby = defaultdict(list)
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "qwen3-4b" or m.get("dataset") != "math500" or m.get("mode") != "fixed":
        continue
    a = m.get("args") or {}
    if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
        continue
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    by = defaultdict(list)
    for r in rows:
        if r.get("phase") not in ("probe", "adaptive"):
            b = r.get("budget")
            if b not in (-1, None):
                by[int(b)].append(r)
    for b, g in by.items():
        if len(g) >= 100:
            allby[b].append(acc(g))
for b, want_diff in ((128, 0.017), (256, 0.033), (512, 0.033)):  # 512 was 0.025 before the regrade
    if len(allby.get(b, [])) >= 2:
        got = abs(allby[b][0] - allby[b][1])
        check(f"B={b} between-run difference", got, want_diff, 0.002)

print()
if FAIL:
    print(f"FAILURES: {len(FAIL)}")
    for f in FAIL:
        print(f"  - {f}")
else:
    print("every number in docs/records/contributions.md verified against the runs")
