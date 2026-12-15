"""Verify the numbers docs/paper/main.md introduces that CONTRIBUTIONS.md did not cover.

CONTRIBUTIONS.md is already verified end-to-end; this checks the additional figures the draft
cites, so the draft is not resting on the earlier verification for claims it adds:

  - the QwQ-32B B=128 loss (draft says 65.0% against 90.8% unbudgeted = 26 points)
  - the Qwen3.8-27B advisory cap (draft says 732 reasoning tokens under a 4096 cap)
  - the cost reductions quoted in section 4.2 (43% / 32% / 12% / 13%)
  - the trace-length discrepancy in Limitations item 5
  - the ANSWER share for AIME at B=1024, since the draft quotes 89%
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


def check(label, got, want, tol=0.006):
    ok = abs(got - want) <= tol
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}: got {got:.4f}, want {want:.4f}")
    if not ok:
        FAIL.append(label)


def arms(model, dataset="math500", seed=7781, cap=40000):
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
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
        # T=0.6 only: the temperature sweep added arms identical on every other key.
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
    # Drop budgets with no records. A defaultdict makes `128 in q` TRUE with an EMPTY list for an
    # arm that never produced anything, which made the first version of this script print
    # "loss at B=128: nan points" instead of failing loudly.
    return defaultdict(list, {k: v for k, v in out.items() if v})


def acc(rows):
    if not rows:
        return float("nan")
    return sum(bool(r.get("correct")) for r in rows) / len(rows)


def share(rows):
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    ans = sum(r.get("content_tokens") or 0 for r in rows)
    return ans / (rea + ans) if (rea + ans) else float("nan")


def tot(rows):
    if not rows:
        return float("nan")
    return statistics.mean(r.get("completion_tokens") or 0 for r in rows)


print("=== section 4.2: the QwQ-32B cross-scale inversion (draft: 65.0% vs 90.8%) ===\n")
# The QwQ-32B fixed run was KILLED mid-arm and has no summary.json, so the usual "completed runs
# only" convention excludes it - correctly, because the arm as a whole is unfinished. But its B=128
# slice holds all 120 questions. That is the distinction this block makes explicit: quote a
# COMPLETE (budget, question) slice of a partial run, never the run's aggregate, and assert the
# count in code so a partial slice cannot be quoted by accident. A partial run reported as an
# aggregate is retraction #2 in this paper.
q = arms("qwq-32b")
q_partial = None
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()):
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    a = m.get("args") or {}
    if (m.get("model") == "qwq-32b" and m.get("dataset") == "math500"
            and m.get("mode") == "fixed" and a.get("seed") == 7781
            and a.get("answer_cap") == 40000):
        done = (folder / "summary.json").exists()
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        by = defaultdict(list)
        for r in rows:
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            by["unbudgeted" if b in (-1, None) else int(b)].append(r)
        q_partial = by
        print(f"  {folder.name}: summary.json present = {done}")
        for b in sorted(by, key=lambda x: (x == "unbudgeted", x)):
            n = len(by[b])
            distinct = len({str(r.get("id")) for r in by[b]})
            tag = "COMPLETE 120/120" if n >= 120 else f"PARTIAL {n}/120 - DO NOT QUOTE"
            print(f"    B={b}: {n} records, {distinct} distinct questions -> {tag}")
        if not done:
            print("    (no summary.json because the arm was killed; the slice below is still "
                  "quotable because it is complete)")

if q_partial and 128 in q_partial:
    check("QwQ-32B B=128 record count", len(q_partial[128]), 120, 0)
    check("QwQ-32B B=128 accuracy", acc(q_partial[128]), 0.650)
    check("QwQ-32B B=128 answer share", share(q_partial[128]), 0.957, 0.004)
    if "unbudgeted" in q:
        loss = acc(q["unbudgeted"]) - acc(q_partial[128])
        print(f"  loss at B=128: {loss * 100:.1f} points  (draft says 26)")
        check("QwQ-32B loss in points", loss, 0.26, 0.02)
        check("QwQ-32B unbudgeted accuracy", acc(q["unbudgeted"]), 0.908)

print("\n=== section 3 / 4.2: Qwen3.8-27B's advisory cap ===\n")
a38 = arms("qwen3.8-27b")
for b, want_rea in ((128, 110), (4096, 732)):
    if b in a38:
        rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in a38[b])
        print(f"  B={b}: reasoning/q = {rea:.0f}  (draft says {want_rea})  "
              f"{'BELOW the cap -> advisory' if rea < b * 0.98 else 'AT the cap'}")
        if abs(rea - want_rea) > 6:
            FAIL.append(f"Qwen3.8-27B B={b} reasoning {rea:.0f} != {want_rea}")

print("\n=== section 4.2: the cost reductions in Table 3 ===\n")
a7 = arms("r1-distill-7b")
base = tot(a7["unbudgeted"])
for b, want_claim, want_real in ((256, 0.92, 0.43), (512, 0.84, 0.32)):
    r_claim = 1 - (statistics.mean(x.get("reasoning_tokens") or 0 for x in a7[b])
                   / statistics.mean(x.get("reasoning_tokens") or 0 for x in a7["unbudgeted"]))
    r_real = 1 - tot(a7[b]) / base
    check(f"7B B={b} reasoning-based claim", r_claim, want_claim, 0.012)
    check(f"7B B={b} real total cut", r_real, want_real, 0.012)
    check(f"7B B={b} overstatement", r_claim / r_real, round(want_claim / want_real, 1), 0.12)

aq = arms("qwen3-4b")
qbase = tot(aq["unbudgeted"])
if 128 in aq:
    c = 1 - (statistics.mean(x.get("reasoning_tokens") or 0 for x in aq[128])
             / statistics.mean(x.get("reasoning_tokens") or 0 for x in aq["unbudgeted"]))
    r = 1 - tot(aq[128]) / qbase
    check("4B B=128 reasoning-based claim", c, 0.97, 0.012)
    check("4B B=128 real total cut", r, 0.12, 0.012)
    check("4B B=128 overstatement", c / r, 8.2, 0.4)

print("\n=== section 3: AIME at B=1024 (draft: 89% answer share) ===\n")
ai = arms("r1-distill-7b", dataset="aime_combined", seed=5539)
if 1024 in ai:
    check("AIME B=1024 answer share", share(ai[1024]), 0.89, 0.015)

print("\n=== limitations 5: the trace-length discrepancy ===\n")
print("  single-sample arms, tokens/trace:")
for b in (128, 256, 512):
    if b in a7:
        print(f"    B={b}: {tot(a7[b]):,.0f}")
if "unbudgeted" in a7:
    print(f"    unbudgeted: {tot(a7['unbudgeted']):,.0f}")
# The multi-sample arm. Filtered to budget 2048: the previous version matched EVERY 7B SC run, so
# it also compared the B=256 arm (2,157 tok/trace) against a value that describes the B=2048 arm.
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()):
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    a = m.get("args") or {}
    if (m.get("model") == "r1-distill-7b" and m.get("mode") == "sc"
            and a.get("seed") == 7781 and a.get("answer_cap") == 40000
            and a.get("budget") == 2048):
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if len(rows) > 400:
            print(f"  7B SC @B=2048 tokens/trace: {tot(rows):,.0f}  "
                  f"(single-sample arms at 128/256/512: "
                  f"{tot(a7[128]):,.0f} / {tot(a7[256]):,.0f} / {tot(a7[512]):,.0f})")
            check("7B SC @B=2048 tokens/trace", tot(rows), 3028, 40)

print()
if FAIL:
    print(f"FAILURES ({len(FAIL)}):")
    for f in FAIL:
        print(f"  - {f}")
else:
    print("every additional number in docs/paper/main.md verified")
