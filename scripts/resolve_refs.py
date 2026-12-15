"""Resolve every cited arXiv ID to a title, so the paper can carry a real References section.

The paper cites 26 works inline via URLs but has no bibliography, and the course requires citing
sources throughout with a References list. This prints, for each cited ID, whatever context the
documents contain plus a fetched title where available, into a file that can be turned into the
reference list.

Fetches are rate-limited and cached to docs/paper/_refs_cache.json so re-running costs nothing.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "docs" / "_refs_cache.json"

DOCS = ["docs/paper/main.md", "docs/paper/tool_report.md", "docs/positioning/prior_work.md",
        "docs/records/contributions.md", "docs/positioning/effort_control.md",
        "docs/findings/answer_relocation.md", "docs/findings/what_to_build.md", "PROGRESS.md",
        "docs/positioning/budget_prediction.md", "docs/positioning/mid_reasoning_budget.md",
        "docs/paper/plan.md", "docs/findings/headroom_correction.md", "README.md"]

ids = {}
for f in DOCS:
    p = ROOT / f
    if not p.exists():
        continue
    t = p.read_text(encoding="utf-8")
    for m in re.finditer(r"arxiv\.org/abs/(\d+\.\d+)", t):
        ids.setdefault(m.group(1), set()).add(f)
    # capture any inline label near the URL
    for m in re.finditer(r"\[?([^\]\(\n]{3,70}?)\]?\(https://arxiv\.org/abs/(\d+\.\d+)\)", t):
        ids.setdefault(m.group(2), set())
        ids[m.group(2)].add("LABEL::" + m.group(1).strip())

cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

print(f"cited arXiv ids: {len(ids)}")
for aid in sorted(ids):
    if aid in cache:
        continue
    try:
        with urllib.request.urlopen(
                f"http://export.arxiv.org/api/query?id_list={aid}", timeout=20) as r:
            body = r.read().decode("utf-8", "replace")
        title = re.search(r"<entry>.*?<title>(.*?)</title>", body, re.S)
        authors = re.findall(r"<author>\s*<name>(.*?)</name>", body, re.S)
        year = re.search(r"<published>(\d{4})", body)
        cache[aid] = dict(
            title=" ".join(title.group(1).split()) if title else "",
            authors=[a.strip() for a in authors[:4]],
            n_authors=len(authors),
            year=year.group(1) if year else "",
        )
        print(f"  fetched {aid}: {cache[aid]['title'][:70]}")
    except Exception as exc:
        cache[aid] = dict(title="", authors=[], n_authors=0, year="", error=str(exc)[:80])
        print(f"  FAILED {aid}: {str(exc)[:70]}")
    time.sleep(3)

CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")

lines = ["# Resolved references", ""]
for aid in sorted(ids):
    c = cache.get(aid, {})
    labels = sorted(x for x in ids[aid] if x.startswith("LABEL::"))
    where = sorted(x for x in ids[aid] if not x.startswith("LABEL::"))
    auth = ", ".join(c.get("authors", [])[:2])
    if c.get("n_authors", 0) > 2:
        auth += " et al."
    lines.append(f"[{aid}] {auth} {c.get('year','')}. {c.get('title','(unresolved)')}")
    if labels:
        lines.append(f"    inline as: {', '.join(l[7:] for l in labels)}")
    lines.append(f"    cited in: {', '.join(where)}")
    lines.append("")
(ROOT / "docs" / "REFERENCES_RESOLVED.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(f"\nwrote docs/paper/references_resolved.md ({len(lines)} lines)")
