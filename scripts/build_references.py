"""Generate the paper's References section from the resolved cache.

The paper cited 31 works inline by URL with no bibliography, which the course requires. This turns
the cache into an ACL-style reference list, ordered by citation ID, and appends it to
docs/paper/main.md after the reproduction appendix.

Three entries have an incorrect ID in an earlier draft that was already corrected once
(Inference Scaling Laws, Are More LLM Calls, Large Language Monkeys); this regenerates all of them
from arXiv rather than from memory so a mistyped ID cannot survive.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cache = json.loads((ROOT / "docs" / "_refs_cache.json").read_text(encoding="utf-8"))

# The documents that cite each id, so the list can be checked for orphans (cited but missing) and
# for dead entries (listed but never cited).
DOCS = ["docs/paper/main.md", "docs/paper/tool_report.md", "docs/positioning/prior_work.md",
        "docs/records/contributions.md", "docs/positioning/effort_control.md",
        "docs/findings/answer_relocation.md", "docs/findings/what_to_build.md"]
cited = set()
for f in DOCS:
    p = ROOT / f
    if p.exists():
        cited.update(re.findall(r"arxiv\.org/abs/(\d+\.\d+)", p.read_text(encoding="utf-8")))

ok = {k: v for k, v in cache.items() if v.get("title")}
missing = sorted(k for k in cache if not cache[k].get("title"))

lines = ["## References", ""]
for aid in sorted(ok):
    v = ok[aid]
    auth = v["authors"][:2]
    a = ", ".join(auth) + (" et al." if v.get("n_authors", 0) > 2 else "")
    mark = "" if aid in cited else "  *(cited in the repository, not in this paper)*"
    lines.append(f"[{aid}] {a} ({v['year']}). {v['title']}. *arXiv preprint "
                 f"arXiv:{aid}*.{mark}")
lines.append("")
if missing:
    lines.append(f"**Unresolved:** {', '.join(missing)} — titles could not be retrieved from arXiv, "
                 f"so they are omitted rather than guessed.")
    lines.append("")

refs = "\n".join(lines)

paper = ROOT / "docs" / "PAPER_DRAFT.md"
text = paper.read_text(encoding="utf-8")
# Idempotent: replace an existing References block rather than appending a second one.
text = re.sub(r"\n## References\n.*?(?=\n## |\Z)", "\n", text, flags=re.S)
if not text.rstrip().endswith("---"):
    text = text.rstrip() + "\n\n---\n"
text = text.rstrip() + "\n\n" + refs
paper.write_text(text, encoding="utf-8", newline="\n")

print(f"references written: {len(ok)}")
print(f"cited across the papers: {len(cited)}")
orphans = sorted(cited - set(ok))
if orphans:
    print(f"cited but UNRESOLVED: {orphans}")
dead = sorted(set(ok) - cited)
if dead:
    print(f"listed but not cited in the paper set: {len(dead)}")
print(f"PAPER_DRAFT now {len(text):,} chars")
