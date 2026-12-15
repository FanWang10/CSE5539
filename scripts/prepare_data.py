#!/usr/bin/env python3
"""Download pinned benchmark JSONL files using only the Python standard library."""

import hashlib
import json
import random
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GSM_REV = "3101c7d5072418e28b9008a6636bde82a006892c"
MATH_REV = "6e4ed1a2a79af7d8630a6b768ec859cb5af4d3be"
SOURCES = {
    "gsm8k_train": (f"https://raw.githubusercontent.com/openai/grade-school-math/{GSM_REV}/grade_school_math/data/train.jsonl", 7473),
    "gsm8k_test": (f"https://raw.githubusercontent.com/openai/grade-school-math/{GSM_REV}/grade_school_math/data/test.jsonl", 1319),
    "math500_test": (f"https://huggingface.co/datasets/HuggingFaceH4/MATH-500/resolve/{MATH_REV}/test.jsonl", 500),
}


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def main():
    folder = ROOT / "data"
    folder.mkdir(exist_ok=True)
    manifest = {"prepared_at": datetime.now(timezone.utc).isoformat(), "files": {}}
    for name, (url, expected_count) in SOURCES.items():
        path = folder / f"{name}.jsonl"
        # Always fetch the pinned source, preventing unverified cached files.
        with urllib.request.urlopen(url, timeout=60) as response:
            content = response.read()
        rows = [json.loads(line) for line in content.splitlines() if line.strip()]
        if len(rows) != expected_count:
            raise ValueError(f"{name}: expected {expected_count} rows, got {len(rows)}")
        required = {"question", "answer"} if name.startswith("gsm8k") else {"problem", "answer", "solution", "level", "subject", "unique_id"}
        if any(not required.issubset(row) for row in rows):
            raise ValueError(f"Unexpected schema: {name}")
        path.write_bytes(content)
        manifest["files"][path.name] = {"url": url, "rows": len(rows), "sha256": sha256(content)}
        print(f"{name}: {len(rows)} rows", flush=True)
    train = [json.loads(line) for line in (folder / "gsm8k_train.jsonl").read_text().splitlines()]
    indices = sorted(random.Random(5539).sample(range(len(train)), 500))
    calibration = "".join(json.dumps({"source_index": i, **train[i]}, ensure_ascii=False) + "\n" for i in indices).encode()
    (folder / "gsm8k_calibration.jsonl").write_bytes(calibration)
    manifest["files"]["gsm8k_calibration.jsonl"] = {
        "source": "gsm8k_train.jsonl", "rows": 500, "seed": 5539,
        "source_indices": indices, "sha256": sha256(calibration),
    }
    manifest["notes"] = ["MATH500 has only a test split; no MATH calibration split is fabricated.",
                         "Calibration is reserved for future work and is not used by the default baseline."]
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
