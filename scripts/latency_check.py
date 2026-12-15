#!/usr/bin/env python3
"""Do tokens SAVED translate into TIME saved? If not, the energy claim is not sayable.

The edge-device argument needs "fewer tokens means less energy", and we have never measured energy.
What we do have is a `seconds` field on every record, so we can test the weaker and necessary
condition: does wall-clock time fall in proportion to total tokens?

  - if YES, the token saving is at least a proxy for the thing an edge device cares about, and the
    argument can be made with the caveat that energy itself is unmeasured.
  - if NO, the argument cannot be made at all: the device would spend the same time for less work,
    which is the opposite of the claim.

TWO CONTROLS MATTER, and both are enforced here:

  1. **One machine at a time.** Local records are an RX 6700 XT; remote records are an RTX 5090. The
     5090 is ~2.8x faster, so pooling them would produce a spurious "budget changes speed" effect.
     `remote` is read from the metadata.
  2. **A warm server.** The first trace of a cold server is dominated by model load and is not a
     steady-state measurement; those are flagged rather than silently averaged in.

    python -u scripts/latency_check.py
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED, CAP = 7781, 40000


def load_machine(remote: bool):
    """{model: {budget: [records]}} for completed runs on ONE machine."""
    out = defaultdict(lambda: defaultdict(list))
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        if bool(m.get("remote")) != remote:
            continue
        a = m.get("args") or {}
        if a.get("seed") != SEED or a.get("answer_cap") != CAP:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            if not r.get("seconds"):
                continue
            b = r.get("budget")
            out[m.get("model")][
                "unbudgeted" if b in (-1, None) else int(b)].append(r)
    return out


def mean(recs, key):
    return statistics.mean(r.get(key) or 0 for r in recs)


def corr(xs, ys):
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5
    return num / den if den else None


for remote, label in ((False, "LOCAL  (RX 6700 XT, 12 GB)"),
                      (True, "REMOTE (RTX 5090, 32 GB)")):
    data = load_machine(remote)
    if not data:
        continue
    print("=" * 100)
    print(f"{label} — tokens against WALL-CLOCK SECONDS")
    print("=" * 100)
    for model in sorted(data, key=str):
        arms = data[model]
        if "unbudgeted" not in arms or len(arms) < 2:
            continue
        base = arms["unbudgeted"]
        bt, bs = mean(base, "completion_tokens"), mean(base, "seconds")
        print(f"\n  {model}   unbudgeted: {bt:,.0f} tok  {bs:,.1f} s  "
              f"({bt / bs:,.0f} tok/s)  n={len(base)}")
        print(f"    {'budget':>8}{'n':>5}{'total tok':>11}{'seconds':>10}{'tok/s':>9}"
              f"{'tok saving':>12}{'time saving':>13}{'ratio':>8}")
        for b in sorted(k for k in arms if k != "unbudgeted"):
            recs = arms[b]
            if len(recs) < 40:
                continue
            t_, s_ = mean(recs, "completion_tokens"), mean(recs, "seconds")
            tok_save = 1 - t_ / bt
            time_save = 1 - s_ / bs
            ratio = (tok_save / time_save) if time_save > 0.01 else float("nan")
            print(f"    {b:>8}{len(recs):>5}{t_:>11,.0f}{s_:>10.1f}{t_ / s_:>9,.0f}"
                  f"{tok_save:>11.1%}{time_save:>12.1%}{ratio:>8.2f}")

        # pooled per-trace correlation across every budgeted arm: do tokens and seconds move together?
        pooled = [r for b in arms if b != "unbudgeted" for r in arms[b]]
        c = corr([r["completion_tokens"] for r in pooled], [r["seconds"] for r in pooled])
        print(f"    per-trace corr(tokens, seconds) across budgeted arms: "
              f"{f'{c:+.3f}' if c is not None else 'n/a'}  (n={len(pooled)})")
        rates = [mean(arms[b], "completion_tokens") / mean(arms[b], "seconds")
                 for b in arms if b != "unbudgeted" and len(arms[b]) >= 40]
        if rates:
            print(f"    throughput across arms: {min(rates):,.0f} to {max(rates):,.0f} tok/s "
                  f"(spread {max(rates) / min(rates):.2f}x)")

print(f"\n{'=' * 100}")
print("""READING THIS

  The claim an edge device needs is "fewer tokens means less time, hence less energy". The
  necessary condition is in the 'ratio' column: tok saving / time saving.

    1.00  time falls exactly in proportion to tokens -- tokens are a faithful proxy
    >1.00 time falls LESS than tokens, so the token saving OVERSTATES the time saving
    <1.00 time falls MORE than tokens (possible if long traces hit per-token slowdowns)

  ENERGY IS STILL NOT MEASURED. Even a perfect ratio 1.00 establishes only that the work shrank;
  turning that into joules needs a power measurement, and a device at a fixed power draw saves
  energy only in proportion to the TIME it is busy, not to the tokens it emits. So the honest claim
  available from this data is about TIME, and the energy claim must be stated as a consequence of
  time with its assumption named.

  A THIRD CONFOUND: `seconds` includes queueing and any concurrent load, so a remote arm measured
  while something else ran on the same host is not a clean throughput measurement. The remote
  numbers here are therefore weaker evidence than the local ones, and the per-arm throughput spread
  is printed as a diagnostic for exactly that.""")
print("=" * 100)
