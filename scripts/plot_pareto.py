#!/usr/bin/env python3
"""Render the accuracy-vs-compute Pareto figure as an SVG, with no third-party dependency.

Produces the figure the proposal promises: accuracy against mean tokens per query, one
point per arm, with the Pareto frontier drawn. SVG is emitted directly so the project
stays installable with the standard library alone.

    python -u scripts/plot_pareto.py
    python -u scripts/plot_pareto.py --include-smoke
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# Per-arm colours, assigned by mode so figures stay consistent across runs.
COLORS = {"greedy": "#d62728", "fixed": "#1f77b4", "sc": "#2ca02c",
          "adaptive": "#9467bd", "unknown": "#7f7f7f"}

W, H = 900, 620
LEFT, RIGHT, TOP, BOTTOM = 100, 60, 50, 90

import sys
sys.path.insert(0, str(ROOT / "scripts"))
from analyze import load_runs  # noqa: E402


def nice_bounds(values):
    lo, hi = min(values), max(values)
    if lo == hi:
        lo, hi = lo * 0.9, hi * 1.1 or 1.0
    pad = (hi - lo) * 0.1
    return lo - pad, hi + pad


def render(runs, title, out_path: Path):
    if not runs:
        return False

    xs = [r["m"]["tok_per_query"] for r in runs]
    ys = [r["m"]["accuracy"] for r in runs]
    x_lo, x_hi = nice_bounds(xs)
    y_lo, y_hi = nice_bounds([y * 100 for y in ys])
    x_lo = 0

    def px(value):
        return LEFT + (value - x_lo) / (x_hi - x_lo) * (W - LEFT - RIGHT)

    def py(value):
        return H - BOTTOM - (value - y_lo) / (y_hi - y_lo) * (H - TOP - BOTTOM)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif">',
        f'<rect width="{W}" height="{H}" fill="white"/>',
        f'<text x="{W/2}" y="28" text-anchor="middle" font-size="17" font-weight="bold">'
        f'{html.escape(title)}</text>',
    ]

    # Axes and gridlines.
    parts.append(f'<line x1="{LEFT}" y1="{H-BOTTOM}" x2="{W-RIGHT}" y2="{H-BOTTOM}" '
                 f'stroke="#333" stroke-width="1.5"/>')
    parts.append(f'<line x1="{LEFT}" y1="{TOP}" x2="{LEFT}" y2="{H-BOTTOM}" '
                 f'stroke="#333" stroke-width="1.5"/>')
    for i in range(6):
        value = y_lo + (y_hi - y_lo) * i / 5
        y = py(value)
        parts.append(f'<line x1="{LEFT}" y1="{y:.1f}" x2="{W-RIGHT}" y2="{y:.1f}" '
                     f'stroke="#e8e8e8" stroke-width="1"/>')
        parts.append(f'<text x="{LEFT-10}" y="{y+4:.1f}" text-anchor="end" font-size="12" '
                     f'fill="#444">{value:.0f}%</text>')
    ticks = 6
    for i in range(ticks + 1):
        value = x_lo + (x_hi - x_lo) * i / ticks
        x = px(value)
        parts.append(f'<line x1="{x:.1f}" y1="{H-BOTTOM}" x2="{x:.1f}" y2="{H-BOTTOM+6}" '
                     f'stroke="#333"/>')
        parts.append(f'<text x="{x:.1f}" y="{H-BOTTOM+22}" text-anchor="middle" font-size="12" '
                     f'fill="#444">{value:,.0f}</text>')

    parts.append(f'<text x="{(LEFT+W-RIGHT)/2:.0f}" y="{H-40}" text-anchor="middle" '
                 f'font-size="13">mean tokens per query (prompt + generated)</text>')
    parts.append(f'<text x="22" y="{(TOP+H-BOTTOM)/2:.0f}" text-anchor="middle" font-size="13" '
                 f'transform="rotate(-90 22 {(TOP+H-BOTTOM)/2:.0f})">accuracy</text>')

    # Pareto frontier: non-dominated points (lower cost, higher accuracy).
    frontier = []
    for run in sorted(runs, key=lambda r: r["m"]["tok_per_query"]):
        acc = run["m"]["accuracy"]
        if not frontier or acc > frontier[-1][1]:
            frontier.append((run["m"]["tok_per_query"], acc))
    if len(frontier) > 1:
        points = " ".join(f"{px(x):.1f},{py(a*100):.1f}" for x, a in frontier)
        parts.append(f'<polyline points="{points}" fill="none" stroke="#999" '
                     f'stroke-width="1.5" stroke-dasharray="5,4"/>')

    # Points.
    for run in runs:
        m = run["m"]
        x, y = px(m["tok_per_query"]), py(m["accuracy"] * 100)
        color = COLORS.get(run["mode"], COLORS["unknown"])
        radius = 5 + min(6, m["mean_traces"])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" '
                     f'fill-opacity="0.75" stroke="{color}" stroke-width="1.5"/>')
        budget = run["args"].get("budget") or run["args"].get("budgets") or ""
        label = f"{run['mode']}{' B=' + str(budget) if budget and run['mode'] == 'fixed' else ''}"
        parts.append(f'<text x="{x:.1f}" y="{y-11:.1f}" text-anchor="middle" font-size="10.5" '
                     f'fill="#222">{html.escape(label)}</text>')

    # Legend.
    lx, ly = W - RIGHT - 130, TOP + 6
    parts.append(f'<rect x="{lx-8}" y="{ly-14}" width="146" height="{18*len(COLORS)+8}" '
                 f'fill="white" fill-opacity="0.85" stroke="#ccc"/>')
    for i, (mode, color) in enumerate(COLORS.items()):
        if mode == "unknown" or not any(r["mode"] == mode for r in runs):
            continue
        row = ly + i * 18
        parts.append(f'<circle cx="{lx+2}" cy="{row-4}" r="5" fill="{color}" fill-opacity="0.8"/>')
        parts.append(f'<text x="{lx+14}" y="{row}" font-size="11.5" fill="#222">{mode}</text>')

    parts.append(f'<text x="{W-RIGHT}" y="{H-14}" text-anchor="end" font-size="10.5" '
                 f'fill="#777">marker size = mean traces per question</text>')
    parts.append("</svg>")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-smoke", action="store_true")
    args = parser.parse_args()

    runs = load_runs(args.include_smoke)
    if not runs:
        print("no runs to plot (try --include-smoke)")
        return

    # One figure per (model, dataset) setting so points are comparable.
    settings = {}
    for run in runs:
        settings.setdefault((run["model"], run["dataset"]), []).append(run)

    out_dir = RESULTS / "analysis"
    written = []
    for (model, dataset), members in sorted(settings.items()):
        if len(members) < 2:
            continue
        path = out_dir / f"pareto_{model}_{dataset}.svg"
        title = f"{model} on {dataset}: accuracy vs compute"
        if render(members, title, path):
            written.append(path)
            print(f"wrote {path}  ({len(members)} arms)")

    if not written:
        print("each setting needs at least 2 arms to plot a frontier; none qualified yet")


if __name__ == "__main__":
    main()
