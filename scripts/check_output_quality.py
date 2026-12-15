#!/usr/bin/env python3
"""Scan recorded generations for degenerate output (loops, token salad).

A quantized KV cache was found to corrupt the R1-Distill 7B, producing repeated-token
salad and non-terminating runs. Before trusting any run, check that its outputs are
actual language. This flags generations by repetition and by the share of alphanumeric
tokens that are single characters.

    python -u scripts/check_output_quality.py
"""

from __future__ import annotations

import collections
import json
import re
import statistics
from pathlib import Path
import run_index  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile(r"[A-Za-z]{2,}")


def degeneracy(text: str) -> dict:
    """Cheap heuristics for garbled or looping text."""
    if not text:
        return {"chars": 0, "word_ratio": 0.0, "max_repeat": 0, "unique_ratio": 0.0}
    words = WORD.findall(text)
    lowered = text.lower()
    # Longest run of a repeated 3+ character substring.
    max_repeat = 0
    for size in (6, 10, 20):
        units = [lowered[i:i + size] for i in range(0, max(1, len(lowered) - size), size)]
        counts = collections.Counter(units)
        if counts:
            max_repeat = max(max_repeat, counts.most_common(1)[0][1])
    return {
        "chars": len(text),
        "word_ratio": len(words) / max(1, len(text) / 6),
        "unique_ratio": len(set(lowered.split())) / max(1, len(lowered.split())),
        "max_repeat": max_repeat,
    }


def main():
    print(f"{'run':<48}{'gens':>6}{'garbled':>9}{'median word ratio':>19}")
    flagged_total = 0
    for folder in run_index.run_dirs(ROOT / "results"):
        path = folder / "generations.jsonl"
        if not folder.is_dir() or not path.exists():
            continue
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        # Only inspect per-trace reasoning text.
        traces = [r for r in rows if r.get("reasoning") or r.get("content")]
        if not traces:
            continue
        stats = [degeneracy((r.get("reasoning") or "") + (r.get("content") or "")) for r in traces]
        # Garbled = almost no real words, or heavy block repetition.
        garbled = [s for s in stats
                   if (s["chars"] > 400 and s["word_ratio"] < 0.05) or s["max_repeat"] >= 8]
        flagged_total += len(garbled)
        ratio = statistics.median(s["word_ratio"] for s in stats)
        print(f"{folder.name[:46]:<48}{len(traces):>6}{len(garbled):>9}{ratio:>19.3f}")

    print(f"\ntotal flagged generations: {flagged_total}")
    print("A clean run should show word ratios near 0.3-0.6 and zero flagged generations.")
    print("word_ratio is words per 6 characters; garbled text like '222222' scores ~0.")


if __name__ == "__main__":
    main()
