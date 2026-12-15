# docs/ — what is here

**Organised 2026-10-07. This file is the map; [`../DOCS.md`](../DOCS.md) is the index of every
document in the repository with its currency marked.**

| folder | what belongs there |
| --- | --- |
| [`paper/`](paper/) | **The paper** and the tool report, plus the section plan and the resolved reference list. Start at [`paper/main.md`](paper/main.md). |
| [`methods/`](methods/) | How the work is done: pipeline, experiment design, budget policy, the training ladder and its stopping rule, and **[OSC](methods/osc.md)** — the cluster runbook. |
| [`findings/`](findings/) | Results and their corrections — relocation, the headroom correction, the length signal, the tail-versus-scale test, the QwQ budget curve, AIME, the floor. |
| [`positioning/`](positioning/) | Prior work and what we claim against it, including the assessments that killed candidate methods. |
| [`course/`](course/) | The assignment handout, its extracted text, and the compliance check against it. |
| [`records/`](records/) | **Historical.** Session logs, remote-host records, pilot results: accurate for their date, and they keep their own superseded numbers on purpose. |

**Where the current numbers live.** Every quoted figure is re-derived from `results/*/generations.jsonl`
by a verifier, not read from a cached summary:

```
scripts/verify_contributions.py   the consolidation document
scripts/verify_paper_draft.py     the figures the paper adds
scripts/verify_sysbudget.py       the system-marker section
scripts/verify_retractions.py     the withdrawn-claim evidence, per run
scripts/verify_relocation.py      the cost-overstatement range
scripts/verify_tool_paper.py      the tool report
scripts/docs_audit.py             stale figures in current documents
scripts/check_links.py            every relative link in the repository resolves
scripts/check_control_chars.py   no shell-injected control characters, balanced fences, LF in the repo
```

**A rule for this folder:** a document that quotes a number must name the script that recomputes it.
Where a number has been superseded, the superseding document says so and the superseded one is moved
to `records/` rather than deleted, because the change is itself a result.
