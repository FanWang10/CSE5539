#!/usr/bin/env python3
"""Download the datasets the proposal names, normalized to one JSONL schema.

Complements `prepare_data.py` (which handles the pinned GitHub/JSONL sources with no
third-party dependency). These additional sets are published as parquet on the Hub,
so this script needs `pyarrow`.

Every output row uses the same keys so downstream code has a single shape to handle:

    id, question, answer, dataset, level, subject, source_repo, source_revision

`level` is the MATH difficulty tier (1-5) where the source provides one, else null.
`answer` is the *grading target* already normalized for the task: a numeric/LaTeX
string for math sets, and "True"/"False" for StrategyQA.

    python -u scripts/ingest_datasets.py
    python -u scripts/ingest_datasets.py --only amc23,aime
"""

import argparse
import hashlib
import io
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# dataset key -> (repo, parquet path, revision-pinned resolve base, expected rows)
SOURCES = {
    "gsm8k_platinum": ("madrylab/gsm8k-platinum", "main/test-00000-of-00001.parquet", 1209),
    "amc23": ("math-ai/amc23", "test-00000-of-00001.parquet", 40),
    "aime2024": ("Maxwell-Jia/AIME_2024", "aime_2024_problems.parquet", 30),
    "aime_validation": ("AI-MO/aimo-validation-aime", "data/train-00000-of-00001.parquet", 90),
    "strategyqa": ("ChilleD/StrategyQA", "data/test-00000-of-00001-bae602f3ee37f4ca.parquet", 687),
}


def fetch(url, timeout=180):
    request = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def repo_revision(repo):
    """Current main revision SHA, so the download is pinned like prepare_data.py does."""
    data = json.loads(fetch(f"https://huggingface.co/api/datasets/{repo}"))
    return data.get("sha") or "unknown"


def to_int_answer(value):
    """AMC/AIME answers arrive as '27.0' or '116'; normalize to a clean string."""
    text = str(value).strip()
    try:
        number = float(text)
        if number.is_integer():
            return str(int(number))
        return repr(number)
    except ValueError:
        return text


def normalize(key, row):
    """Map a source row onto the shared schema."""
    if key == "gsm8k_platinum":
        return {"question": row["question"], "answer": row["answer"],
                "level": None, "subject": None, "id": row.get("cleaning_status")}

    if key == "amc23":
        return {"question": row["question"], "answer": to_int_answer(row["answer"]),
                "level": None, "subject": "AMC23", "id": str(row["id"])}

    if key == "aime2024":
        return {"question": row["Problem"], "answer": to_int_answer(row["Answer"]),
                "level": None, "subject": "AIME2024", "id": str(row["ID"])}

    if key == "aime_validation":
        return {"question": row["problem"], "answer": to_int_answer(row["answer"]),
                "level": None, "subject": "AIME", "id": str(row["id"])}

    if key == "strategyqa":
        # Boolean QA: keep the label as a plain string for exact-match grading.
        answer = row["answer"]
        if isinstance(answer, bool):
            answer = "True" if answer else "False"
        return {"question": row["question"], "answer": str(answer),
                "level": None, "subject": "StrategyQA", "id": str(row.get("qid"))}

    raise KeyError(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="comma-separated subset of dataset keys")
    parser.add_argument("--manifest", type=Path, default=DATA / "manifest_datasets.json")
    args = parser.parse_args()

    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise SystemExit("pyarrow is required for these parquet sources: pip install pyarrow")

    keys = list(SOURCES)
    if args.only:
        keys = [k.strip() for k in args.only.split(",")]

    DATA.mkdir(exist_ok=True)
    manifest = json.loads(args.manifest.read_text()) if args.manifest.exists() else {}
    manifest.setdefault("files", {})

    for key in keys:
        repo, path, expected = SOURCES[key]
        print(f"\n=== {key}  ({repo}/{path}) ===", flush=True)
        revision = repo_revision(repo)
        url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{path}"
        try:
            raw = fetch(url)
        except Exception as exc:
            print(f"  FETCH FAIL {type(exc).__name__}: {exc}", flush=True)
            continue

        table = pq.read_table(io.BytesIO(raw))
        rows = table.to_pylist()
        if len(rows) != expected:
            print(f"  WARNING: expected {expected} rows, got {len(rows)}", flush=True)

        records = []
        for row in rows:
            normalized = normalize(key, row)
            normalized.update({"dataset": key, "source_repo": repo, "source_revision": revision})
            records.append(normalized)

        out = DATA / f"{key}.jsonl"
        payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        out.write_text(payload, encoding="utf-8")

        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        manifest["files"][out.name] = {
            "source_repo": repo, "source_path": path, "source_revision": revision,
            "url": url, "rows": len(records), "sha256": digest,
            "schema": ["id", "question", "answer", "dataset", "level", "subject",
                       "source_repo", "source_revision"],
        }
        print(f"  wrote {out.name}: {len(records)} rows  sha256={digest[:16]}…", flush=True)

    manifest["prepared_at"] = datetime.now(timezone.utc).isoformat()
    manifest["notes"] = [
        "Normalized dataset ingestion for the proposal's benchmark suite.",
        "level is the MATH difficulty tier where the source provides one; null otherwise.",
        "aime2024 is the 30-problem 2024 AIME set; aime_validation is the 90-problem "
        "AIMO validation split covering 2022-2024, usable as a hard tail.",
        "StrategyQA is boolean QA; answer is the string True or False.",
    ]
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\nwrote manifest {args.manifest}")

    print("\n=== dataset sizes ===")
    for key in keys:
        path = DATA / f"{key}.jsonl"
        if path.exists():
            n = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
            print(f"  {key:<18} {n:>5} rows")


if __name__ == "__main__":
    main()
