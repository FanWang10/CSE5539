#!/usr/bin/env python3
"""Figures for the final report, from the per-trace records in results/.

    python -X utf8 scripts/make_report_figures.py

Writes Final_Report_tex/figures/{budget_curves,mechanism_bars,relocation_scatter}.pdf (and .png
previews). Colors are the first three categorical slots of the validated reference palette
(blue, orange, aqua), in fixed order; text stays in neutral ink.
"""

from __future__ import annotations

import json
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = ROOT / "Final_Report_tex" / "figures"

BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
BUDGETS = [512, 1024, 2048, 4096, 8192]
MODELS = {"r1-7b": "R1-Distill-Qwen-7B", "qwen3-4b": "Qwen3-4B"}

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "legend.fontsize": 7.5,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.5,
    "pdf.fonttype": 42, "mathtext.fontset": "stix", "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


def load(name: str) -> list:
    path = RES / name / "generations.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if not r.get("error")]


def at(rows, b):
    return [r for r in rows if r["thinking_budget"] == b]


def acc(rows):
    return 100 * st.mean(bool(r["correct"]) for r in rows)


def ans(rows):
    return st.mean(r["content_tokens"] for r in rows)


def think(rows):
    return st.mean(r["reasoning_tokens"] for r in rows)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf")
    fig.savefig(OUT / f"{name}.png", dpi=200)
    plt.close(fig)


def budget_curves():
    """Accuracy and answer length against the thinking budget, force vs cap, both models."""
    fig, axes = plt.subplots(2, 2, figsize=(6.3, 3.6), sharex=True)
    for col, (key, label) in enumerate(MODELS.items()):
        cap, force = load(f"final-cap-{key}-math500"), load(f"final-force-{key}-math500")
        free = load(f"final-unbudgeted-{key}-math500")
        for row, (metric, ylabel) in enumerate(((acc, "Accuracy (%)"), (ans, "Answer tokens"))):
            ax = axes[row][col]
            ref = metric(free)
            ax.axhline(ref, color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=1)
            for rows, name, color, marker in ((cap, "cap", BLUE, "o"), (force, "force", ORANGE, "s")):
                ys = [metric(at(rows, b)) for b in BUDGETS]
                ax.plot(BUDGETS, ys, color=color, lw=1.6, marker=marker, ms=4.5,
                        markeredgecolor="white", markeredgewidth=0.8, label=name, zorder=3)
            ax.set_xscale("log", base=2)
            ax.set_xticks(BUDGETS, [str(b) for b in BUDGETS])
            ax.minorticks_off()
            ax.text(BUDGETS[0], ref, " unbudgeted", color=INK2, fontsize=7, va="bottom", ha="left")
            if row == 0:
                ax.set_title(label, color=INK)
                ax.set_ylim(75, 94)
            else:
                ax.set_xlabel("Thinking budget $B$ (tokens)")
                ax.set_ylim(300, 760)
            if col == 0:
                ax.set_ylabel(ylabel)
    axes[0][0].legend(loc="lower right", frameon=False, handlelength=2.2)
    fig.align_ylabels(axes[:, 0])
    fig.subplots_adjust(wspace=0.22, hspace=0.12)
    save(fig, "budget_curves")


def mechanism_bars():
    """Thinking and answer tokens per question for each intervention on R1-7B."""
    arms = [("cap (control)", "final-cap-r1-7b-math500"),
            ("exit, plain", "mech-exit-plain-r1-7b-math500"),
            ("exit, Qwen3 wording", "mech-exit-qwen-r1-7b-math500"),
            ("paragraph cut", "mech-boundary-r1-7b-math500"),
            ("answer limit 512", "mech-anscap512-r1-7b-math500"),
            ("answer limit 8192", "mech-anscap8192-r1-7b-math500")]
    data = {name: load(d) for name, d in arms}
    fig, axes = plt.subplots(2, 1, figsize=(3.1, 3.3), sharex=True)
    for ax, b in zip(axes, (1024, 2048)):
        ys = list(range(len(arms)))[::-1]
        for y, (name, _) in zip(ys, arms):
            rows = at(data[name], b)
            t, a = think(rows), ans(rows)
            ax.barh(y, t, color=BLUE, height=0.62, edgecolor="white", linewidth=1.0)
            ax.barh(y, a, left=t, color=ORANGE, height=0.62, edgecolor="white", linewidth=1.0)
            ax.text(t + a + 40, y, f"{acc(rows):.1f}%", va="center", fontsize=7, color=INK)
        ax.set_yticks(ys, [name for name, _ in arms])
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", visible=True)
        ax.set_axisbelow(True)
        ax.set_xlim(0, 3000)
        ax.set_title(f"$B = {b}$", loc="left", color=INK)
    axes[1].set_xlabel("Tokens per question (accuracy at bar end)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=BLUE), plt.Rectangle((0, 0), 1, 1, color=ORANGE)]
    axes[0].legend(handles, ["thinking", "answer"], loc="lower right", frameon=False, ncol=2,
                   bbox_to_anchor=(1.0, 1.0), borderaxespad=0.1, handlelength=1.2)
    fig.subplots_adjust(hspace=0.3)
    save(fig, "mechanism_bars")


def relocation_scatter():
    """Per question: thinking removed by the cap against extra answer tokens, with origin fits."""
    fig, ax = plt.subplots(figsize=(3.1, 2.3))
    ax.axhline(0, color=INK2, lw=0.6, zorder=1)
    for (key, label), color, marker in zip(MODELS.items(), (BLUE, AQUA), ("o", "^")):
        cap, free = load(f"final-cap-{key}-math500"), load(f"final-unbudgeted-{key}-math500")
        nat = {r["id"]: r for r in free if r["think_end"] == "natural"}
        pts = []
        for r in cap:
            ref = nat.get(r["id"])
            if ref is None or r["think_end"] != "budget" or ref["reasoning_tokens"] <= r["thinking_budget"]:
                continue
            pts.append((ref["reasoning_tokens"] - r["reasoning_tokens"],
                        r["content_tokens"] - ref["content_tokens"]))
        xs, ys = zip(*pts)
        k = sum(x * y for x, y in pts) / sum(x * x for x in xs)
        ax.scatter(xs, ys, s=9, color=color, alpha=0.55, marker=marker, linewidths=0, zorder=2, rasterized=True)
        top = max(xs)
        ax.plot([0, top], [0, k * top], color=color, lw=1.6, zorder=3)
        ax.text(top, k * top, f" {'R1-7B' if key == 'r1-7b' else label}\n slope {k:.2f}",
                color=INK, fontsize=7, va="center")
    ax.set_xlabel("Thinking tokens removed by the cap")
    ax.set_ylabel("Extra answer tokens")
    ax.set_xlim(0, None)
    fig.subplots_adjust(right=0.8)
    save(fig, "relocation_scatter")


if __name__ == "__main__":
    budget_curves()
    mechanism_bars()
    relocation_scatter()
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.pdf"))))
