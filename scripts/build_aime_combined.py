"""Build data/aime_combined.jsonl: aime2024 + aime_validation, IDs made unique.

Motivation: AIME at n=30 is the project's weakest evidence. A 7-point effect there is roughly two
questions, and the power check puts the interval at about 33 points wide. `aime_validation.jsonl`
holds 90 further AIME problems that were ingested and never run, which takes the hard set to n=120
- inside the 100-150 range the power analysis says is needed.

IDs are prefixed by source because both files use small integer ids and would collide, which would
silently merge distinct questions in the grader and the paired analyses.
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "data" / "aime_combined.jsonl"

rows = []
seen = Counter()
for source in ("aime2024", "aime_validation"):
    path = ROOT / "data" / f"{source}.jsonl"
    n_before = len(rows)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        # Prefix the id so the two sources cannot collide, preserving the original for traceability.
        r["original_id"] = r.get("id")
        r["id"] = f"{source}:{r.get('id')}"
        r["source_split"] = source
        rows.append(r)
    print(f"  {source}: {len(rows) - n_before} rows")

ids = [r["id"] for r in rows]
dupes = [i for i, c in Counter(ids).items() if c > 1]
print(f"\ntotal: {len(rows)} rows, {len(set(ids))} unique ids, {len(dupes)} duplicates")
if dupes:
    raise SystemExit(f"duplicate ids remain: {dupes[:5]}")

# Sanity: every row needs a question and an answer.
missing = [r["id"] for r in rows if not r.get("question") or r.get("answer") in (None, "")]
print(f"rows missing question or answer: {len(missing)}")
if missing:
    raise SystemExit(f"incomplete rows: {missing[:5]}")

# Check the answers look like AIME answers (integers 0-999).
bad = []
for r in rows:
    a = str(r["answer"]).strip()
    if not a.lstrip("-").isdigit() or not (0 <= int(a) <= 999):
        bad.append((r["id"], a))
print(f"answers that are not 0-999 integers: {len(bad)}")
for i, a in bad[:5]:
    print(f"    {i}: {a!r}")

out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
print(f"\nwrote {out} ({out.stat().st_size / 1024:.0f} KB)")
