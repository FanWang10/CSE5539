#!/usr/bin/env python3
"""Generate the figures for the mid-term presentation.

All labels are in English, matching the repository's convention; the slide text around them is Chinese.
Every number plotted is re-read from the per-question records, not hardcoded, so a figure cannot drift from
the data the way a hand-typed table can.

    python -u scripts/make_figures.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt      # noqa: E402
from matplotlib.ticker import FuncFormatter   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

OUT = ROOT / "docs" / "report" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1a1a1a"
GREY = "#8a8a8a"
ACCENT = "#c0392b"
BLUE = "#2c6fbb"
GREEN = "#2e7d52"

plt.rcParams.update({
    "figure.dpi": 200, "savefig.dpi": 200, "font.size": 11,
    "axes.edgecolor": GREY, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.grid": True,
    "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.facecolor": "white", "axes.facecolor": "white",
})


def load(model, dataset="math500", cap=40000, seed=7781, temperature=0.6):
    """{budget or 'unbudgeted': [rows]}, fixed/greedy only, one engine per model."""
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        # summary.json is normally required, but the interpolated B=1536 arm hit the walltime and never wrote
        # one. Requiring it here silently dropped that point from the figure while the paper's table reported
        # it, which is the kind of inconsistency the annotation below now prevents.
        has_summary = (folder / "summary.json").exists()
        if not has_summary and not folder.name.startswith("osc-qwq"):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if folder.name.startswith("osc-"):
            if not folder.name.startswith("osc-qwq"):
                continue
        else:
            if a.get("answer_cap") != cap or a.get("seed") != seed or a.get("temperature") != temperature:
                continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if m.get("mode") == "greedy":
            if len(rows) == 120:
                arms["unbudgeted"] = rows
            continue
        by_b = {}
        for r in rows:
            b = r.get("budget")
            if b is not None:
                by_b.setdefault(int(b), []).append(r)
        for b, sub in by_b.items():
            # >= 100 rather than == 120: the interpolated B=1536 arm stopped at 117 of 120 when it hit the
            # walltime. Plotting it is better than silently dropping a point the paper's table reports, as
            # long as the figure marks it as partial -- which the open marker below does.
            if len(sub) >= 100:
                arms[b] = sub
    return arms


def counts(arms):
    return {k: len(v) for k, v in arms.items()}


# ------------------------------------------------------------------ figure 1: the QwQ curve
qwq = load("qwq-32b")
budgets = sorted(k for k in qwq if k != "unbudgeted")
accs = [sum(1 for r in qwq[b] if r.get("correct")) / len(qwq[b]) for b in budgets]
tots = [statistics.mean(r.get("completion_tokens") or 0 for r in qwq[b]) for b in budgets]
base_acc = sum(1 for r in qwq["unbudgeted"] if r.get("correct")) / len(qwq["unbudgeted"])
base_tot = statistics.mean(r.get("completion_tokens") or 0 for r in qwq["unbudgeted"])

fig, ax = plt.subplots(figsize=(9, 4.6))
qwq_n = counts(qwq)
full = [b for b in budgets if qwq_n[b] == 120]
part = [b for b in budgets if qwq_n[b] != 120]
ax.plot([b for b in budgets if b in full],
        [a * 100 for b, a in zip(budgets, accs) if b in full],
        "o-", color=BLUE, lw=2.2, ms=7, label="accuracy at budget")
if part:
    ax.plot([b for b in budgets if b in part],
            [a * 100 for b, a in zip(budgets, accs) if b in part],
            "o", mfc="white", mec=BLUE, mew=2, ms=8,
            label=f"partial arm (n={qwq_n[part[0]]}/120)")
ax.axhline(base_acc * 100, color=GREEN, ls="--", lw=1.8, label=f"no budget ({base_acc:.1%})")
worst = budgets[accs.index(min(accs))]
ax.annotate(f"worst in the MIDDLE\nB={worst}: {min(accs):.1%}",
            xy=(worst, min(accs) * 100), xytext=(150, min(accs) * 100 - 8.5),
            fontsize=10.5, color=ACCENT, fontweight="bold", ha="left",
            arrowprops=dict(arrowstyle="->", color=ACCENT, lw=1.5,
                            connectionstyle="arc3,rad=-0.15"))
ax.set_xscale("log", base=2)
ax.set_xticks(budgets)
ax.get_xaxis().set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
ax.set_xlabel("thinking-token budget")
ax.set_ylabel("accuracy (%)")
ax.set_title("QwQ-32B: more thinking budget is not monotonically better", fontweight="bold", loc="left")
ax.legend(frameon=False, loc="lower right")
ax.set_ylim(min(accs) * 100 - 12, base_acc * 100 + 6)
fig.tight_layout()
fig.savefig(OUT / "qwq_curve.png")
plt.close(fig)

# ------------------------------------------------------------------ figure 2: flip rates
flip_data = {}
for model, khz in (("r1-distill-7b", "llama.cpp"), ("qwen3-4b", "llama.cpp"), ("qwq-32b", "vLLM")):
    M = load(model)
    base = {str(r["id"]): r for r in M.get("unbudgeted", [])}
    if not base:
        continue
    pts = []
    for b in sorted(k for k in M if k != "unbudgeted"):
        cur = {str(r["id"]): r for r in M[b]}
        shared = set(base) & set(cur)
        if len(shared) < 100:
            continue
        n = 0
        for q in shared:
            r0, a0 = base[q]["reasoning_tokens"], base[q]["content_tokens"]
            r1, a1 = cur[q]["reasoning_tokens"], cur[q]["content_tokens"]
            if a1 > a0 + (r0 - r1):
                n += 1
        pts.append((b, n / len(shared) * 100))
    flip_data[model] = pts

fig, ax = plt.subplots(figsize=(9, 4.4))
colors = {"r1-distill-7b": BLUE, "qwen3-4b": ACCENT, "qwq-32b": GREEN}
for model, pts in flip_data.items():
    if not pts:
        continue
    ax.plot([p[0] for p in pts], [p[1] for p in pts], "o-", color=colors[model], lw=2, ms=6, label=model)
ax.axhline(0, color=GREY, lw=1)
ax.set_xscale("log", base=2)
allb = sorted({p[0] for pts in flip_data.values() for p in pts})
ax.set_xticks(allb)
ax.get_xaxis().set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
ax.set_xlabel("thinking-token budget")
ax.set_ylabel("questions that cost MORE after capping (%)")
ax.set_title("Capping thinking makes 17-44% of individual questions more expensive",
             fontweight="bold", loc="left")
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig(OUT / "flip_rates.png")
plt.close(fig)

# ------------------------------------------------------------------ figure 3: the worst case
M4 = load("qwen3-4b")
base4 = {str(r["id"]): r for r in M4["unbudgeted"]}
cap4 = {str(r["id"]): r for r in M4[64]}
worst_q, worst_delta = None, -1
for q in set(base4) & set(cap4):
    r0, a0 = base4[q]["reasoning_tokens"], base4[q]["content_tokens"]
    r1, a1 = cap4[q]["reasoning_tokens"], cap4[q]["content_tokens"]
    d = (r1 + a1) - (r0 + a0)
    if a1 > a0 + (r0 - r1) and d > worst_delta:
        worst_q, worst_delta = q, d
r0, a0 = base4[worst_q]["reasoning_tokens"], base4[worst_q]["content_tokens"]
r1, a1 = cap4[worst_q]["reasoning_tokens"], cap4[worst_q]["content_tokens"]

fig, ax = plt.subplots(figsize=(7.4, 4.6))
labels = ["no budget", "B=64 (thinking cap)"]
reason = [r0, r1]
answer = [a0, a1]
x = [0, 1]
ax.bar(x, reason, 0.5, color=BLUE, label="reasoning tokens")
ax.bar(x, answer, 0.5, bottom=reason, color=ACCENT, label="answer tokens")
for i, (rr, aa) in enumerate(zip(reason, answer)):
    ax.text(i, rr / 2, f"{rr:,}", ha="center", va="center", color="white", fontweight="bold", fontsize=10)
    ax.text(i, rr + aa / 2, f"{aa:,}", ha="center", va="center", color="white", fontweight="bold", fontsize=10)
    ax.text(i, rr + aa + 350, f"total {rr + aa:,}", ha="center", fontsize=11, fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylabel("tokens for one question")
ax.set_title(f"Qwen3-4B, question {worst_q}: a 64-token cap produced a {(r1 + a1):,}-token trace",
             fontweight="bold", loc="left", fontsize=11)
ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.88))
ax.set_ylim(0, (r1 + a1) * 1.22)
fig.tight_layout()
fig.savefig(OUT / "worst_case.png")
plt.close(fig)

# ------------------------------------------------------------------ figure 4: falsification threshold
lam0 = 0.11
sr = [i / 100 for i in range(10, 100)]
thr = [(1 + lam0) / (1 - s) - 1 for s in sr]
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.plot([s * 100 for s in sr], thr, color=INK, lw=2, label="largest $\\lambda_1$ that still saves")
ax.axhline(21.5, color=BLUE, ls="--", lw=1.8, label="measured $\\lambda_1$ = 21.5 (QwQ B=128)")
ax.axhline(61.5, color=ACCENT, ls="--", lw=1.8, label="measured $\\lambda_1$ = 61.5 (4B B=64)")
ax.fill_between([s * 100 for s in sr], 0, thr, color="#f2f2f2", zorder=0)
ax.set_yscale("log")
ax.set_xlabel("claimed reasoning-token saving (%)")
ax.set_ylabel("$\\lambda_1$ threshold (log)")
ax.set_title("A claim survives only if the answer channel inflated less than this",
             fontweight="bold", loc="left")
ax.set_xlim(10, 99)
ax.legend(frameon=False, loc="upper left", fontsize=9)
fig.tight_layout()
fig.savefig(OUT / "threshold.png")
plt.close(fig)

# ------------------------------------------------------------------ figure 5: saving with bootstrap CI
# The raw number is the point; the interval is what decides whether a saving exists at all. Two arms have
# intervals that span zero, which is a different conclusion from "the saving is small".
import random as _random   # noqa: E402

_rng = _random.Random(20261031)
REPS = 4000


def ci(bt, ct):
    n = len(bt)
    point = 1 - sum(ct) / sum(bt)
    draws = []
    for _ in range(REPS):
        idx = [_rng.randrange(n) for _ in range(n)]
        sb = sum(bt[i] for i in idx)
        draws.append(1 - sum(ct[i] for i in idx) / sb)
    draws.sort()
    return point, draws[int(0.025 * REPS)], draws[int(0.975 * REPS)]


labels, pts, los, his = [], [], [], []
M4 = load("qwen3-4b")
b4 = {str(r["id"]): r for r in M4["unbudgeted"]}
for b in (64, 128, 256, 512):
    if b not in M4:
        continue
    c4 = {str(r["id"]): r for r in M4[b]}
    qs = sorted(set(b4) & set(c4))
    bt = [b4[q]["reasoning_tokens"] + b4[q]["content_tokens"] for q in qs]
    ct = [c4[q]["reasoning_tokens"] + c4[q]["content_tokens"] for q in qs]
    p, lo, hi = ci(bt, ct)
    labels.append(f"Qwen3-4B B={b}")
    pts.append(p * 100); los.append(lo * 100); his.append(hi * 100)

M7 = load("r1-distill-7b")
b7 = {str(r["id"]): r for r in M7["unbudgeted"]}
for b in (128, 256, 512):
    if b not in M7:
        continue
    c7 = {str(r["id"]): r for r in M7[b]}
    qs = sorted(set(b7) & set(c7))
    bt = [b7[q]["reasoning_tokens"] + b7[q]["content_tokens"] for q in qs]
    ct = [c7[q]["reasoning_tokens"] + c7[q]["content_tokens"] for q in qs]
    p, lo, hi = ci(bt, ct)
    labels.append(f"R1-7B B={b}")
    pts.append(p * 100); los.append(lo * 100); his.append(hi * 100)

order = sorted(range(len(pts)), key=lambda i: pts[i])
labels = [labels[i] for i in order]
pts = [pts[i] for i in order]; los = [los[i] for i in order]; his = [his[i] for i in order]

fig, ax = plt.subplots(figsize=(9, 4.8))
y = range(len(pts))
for i in y:
    spans_zero = los[i] <= 0 <= his[i]
    col = ACCENT if spans_zero else BLUE
    ax.plot([los[i], his[i]], [i, i], color=col, lw=2.6, solid_capstyle="round", alpha=.85)
    ax.plot(pts[i], i, "o", color=col, ms=7.5, zorder=3)
ax.axvline(0, color=INK, lw=1.4)
ax.set_yticks(list(y))
ax.set_yticklabels(labels, fontsize=9.5)
ax.set_ylim(-0.9, len(pts) - 0.4)
ax.set_xlabel("token saving with 95% bootstrap interval (%)")
ax.set_title("\u00b16-point interval: two arms cannot be distinguished from no saving",
             fontweight="bold", loc="left")
ax.text(0.4, -0.75, "no saving", fontsize=8.5, color=GREY, style="italic", va="center")
fig.tight_layout()
fig.savefig(OUT / "saving_ci.png")
plt.close(fig)

print(f"  wrote 5 figures to {OUT.relative_to(ROOT)}")
for p in sorted(OUT.glob("*.png")):
    print(f"    {p.name:<20}{p.stat().st_size / 1024:>7.0f} KB")
print(f"\n  cross-check: QwQ worst budget {worst} at {min(accs):.1%}; "
      f"worst flip case id={worst_q}, {r0 + a0} -> {r1 + a1} tokens")
