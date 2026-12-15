#!/usr/bin/env python3
"""Separate PUBLISHABLE FINDINGS from PROJECT BOOKKEEPING in this paper's documents.

Seven (now nine) conclusions were withdrawn during this work, and the paper currently presents all
of them as section 8, "Seven withdrawn claims". That conflates two different things:

  A PUBLISHABLE FINDING is a claim about the WORLD that turned out to be false and whose refutation
  is evidence. "Budget tables of this kind cannot support per-question claims" is a fact about a
  measurement practice, and the fact that a competent team believed otherwise for a week is part of
  why it matters.

  PROJECT BOOKKEEPING is a claim about US. "This line said 24.1 where the records say 25.8" is the
  ordinary process of doing research; it is not a contribution, and a reader outside the project has
  no reason to care. Putting it in the paper spends the reader's attention on our ledger.

The distinction is operational: does the item change what a READER should do, or only what WE did?
This audits each item and reports which category it falls into, so the rewrite is decided by the
text rather than by taste.

    python -u scripts/audit_retraction_framing.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each withdrawn claim, classified by whether the refutation teaches a READER something about the
# subject or only records what this project did.
ITEMS = [
    dict(
        n=1,
        claim="a 1,024-token budget collapses AIME by 40 points",
        truth="an answer-cap artifact truncated the arms under test",
        teaches_reader=True,
        why="It is a fact about the METHOD: capping the answer channel silently truncates the "
            "condition you meant to measure. Any reader who caps generations has this exposure. "
            "Our believing the wrong number is incidental; the mechanism is the finding.",
    ),
    dict(
        n=2,
        claim="per-question allocation has no headroom on MATH500 (+0.0)",
        truth="an n=30 grid with a binding cap; at n=120 the oracle is a Pareto improvement",
        teaches_reader=True,
        why="It is a fact about the PHENOMENON and about POWER: the headroom is real but small, and "
            "an underpowered grid with a binding cap hides it. The +2.5 to +6.7 figure only became "
            "visible after the artifact and the sample size were both fixed.",
    ),
    dict(
        n=3,
        claim="the flat accuracy curve is a property of the 7B",
        truth="it inverts at 32B: QwQ-32B loses 25.8 points at B=128 where Qwen3-4B loses nothing",
        teaches_reader=True,
        why="It is a fact about the MODELS, and it is the paper's cross-scale result. Presented as "
            "'budget tolerance is model-specific and inverts', it is a finding; presented as 'we "
            "were wrong about the 7B' it is a diary entry.",
    ),
    dict(
        n=4,
        claim="the self-consistency gain is entirely at Level 1",
        truth="a stale summary.json scored with an old last-trace metric; the gain is at L4",
        teaches_reader=False,
        why="The refutation is about a cached derived artifact in OUR pipeline disagreeing with our "
            "own records. No reader can act on it. It belongs in the repository history, not in a "
            "paper - and it duplicates the lesson of finding 1 rather than adding to it.",
    ),
    dict(
        n=5,
        claim="self-estimated budgets are badly miscalibrated",
        truth="the model never produced a budget at all: 0/13 and 0/20 parseable",
        teaches_reader=True,
        why="It is a fact about the METHOD being tested: prompt-only budget prediction does not "
            "emit a usable number, so the mechanism was never exercised. That is the negative "
            "result, and it stands on its own without the word 'retraction'.",
    ),
    dict(
        n=6,
        claim="the single-sample noise floor is 5.4-13.8%",
        truth="3.4-3.5% when powered on two families at two budgets",
        teaches_reader=True,
        why="It is the paper's headline measurement. The old range was an underpowered estimate, "
            "which is exactly what the paper warns about - but the CONTRIBUTION is the number and "
            "the 2x2, not the fact that we revised it.",
    ),
    dict(
        n=7,
        claim="the floor is regime-invariant across the 2x2",
        truth="it is not, for one family: 7B gives 3.4% loose against 6.2% tight, 4B gives 3.5% at both",
        teaches_reader=True,
        why="It is a fact about the MEASUREMENT's behaviour: instability concentrates where traces "
            "are long or the cap is tight. That a plausible invariant failed is the content.",
    ),
    dict(
        n=8,
        claim="Qwen3-4B loses 2.5 points at B=128 (quoted in the retraction table)",
        truth="it loses nothing; 2.5 was the gap between two B=128 runs",
        teaches_reader=False,
        why="Pure bookkeeping. The corrected contrast (25.8 against nothing) is stronger, but the "
            "ERROR is ours and the READER learns nothing from it beyond 'they check their numbers'.",
    ),
    dict(
        n=9,
        claim="QwQ-32B loses 24.1 points at B=128 (quoted in TASKS.md and PROGRESS.md)",
        truth="25.8 points",
        teaches_reader=False,
        why="Arithmetic bookkeeping on our own side documents, which are not the paper.",
    ),
]

print("=" * 94)
print("WHAT BELONGS IN THE PAPER vs WHAT BELONGS IN THE REPOSITORY")
print("=" * 94)

findings = [i for i in ITEMS if i["teaches_reader"]]
ledger = [i for i in ITEMS if not i["teaches_reader"]]

print(f"\n## A. Refutations that are FINDINGS about the subject ({len(findings)})\n")
for i in findings:
    print(f"  {i['n']}. {i['claim']}")
    print(f"     actually: {i['truth']}")
    print(f"     -> keep, and rewrite as a finding. {i['why']}\n")

print(f"## B. Refutations that are PROJECT BOOKKEEPING ({len(ledger)})\n")
for i in ledger:
    print(f"  {i['n']}. {i['claim']}")
    print(f"     actually: {i['truth']}")
    print(f"     -> move to the repository. {i['why']}\n")

print("=" * 94)
print(f"RESULT: {len(findings)} of {len(ITEMS)} are FINDINGS a reader can act on; "
      f"{len(ledger)} are bookkeeping.")
print(f"""
A section titled "Seven withdrawn claims" therefore over-counts the reader-relevant ones by
{7 - len(findings)} and frames all seven as corrections. The fix is not to delete material - it is
to present the {len(findings)} SUBJECT findings where they belong, in the results, and to keep the
{len(ledger)} self-corrections in the repository rather than in the paper.""")

print("\n" + "=" * 94)
print("THE CHANGE LIST")
print("=" * 94)
print("""
1. ABSTRACT. Rewrite to lead with the four measurements. Delete the sentence that states how many
   claims were withdrawn, and delete the phrase "retract our own earlier claim". The fact that we
   held a wrong belief for a week is not part of what a reader takes away.

2. RESULTS. FIVE items currently framed as retractions become results, because each is a fact about
   the subject:
     - "capping the answer channel silently truncates the condition you meant to measure" (§4.2,
       as a measurement hazard, with the 12-18% cap-fire rates as evidence)
     - "oracle headroom is +2.5 to +6.7 and only visible at n=120 with a non-binding cap" (§4.3)
     - "budget tolerance is model-specific and inverts across scale: 25.8 points against nothing"
       (§4.2 - already stated as a finding there; the retraction framing is redundant)
     - "prompt-only budget prediction emits no usable number: 0/13, 0/20" (§5.1, already a finding)
     - "the single-sample noise floor is 3.4-3.5%" (§4.1, the headline)
   One more, item 7, becomes a QUALIFICATION inside §4.1 rather than a retraction: the floor is not
   regime-invariant for one family, which sharpens the finding.

3. DELETE section 8 entirely. Its content is: four references to our own ledger (a stale
   summary.json, an n=30 underpowered estimate, a wrong B=128 arithmetic, a 24.1/25.8 slip). None
   changes what a reader should do. The repository keeps them - PROGRESS.md already does, with the
   old values visible - and the paper does not.

4. REPLACE section 8 with a short "Measurement hazards" subsection in the setup or limitations,
   carrying only the hazards a reader will actually meet:
     - the answer cap truncating the condition under test
     - one sample per cell
     - a budget flag that is advisory on some models
     - mixing seeds or caps across arms
   Each gets one sentence and a pointer to the script that detects it. This is the SAME material,
   addressed to the reader, and it is 15 lines instead of 40.

5. INTRODUCTION. The sentence "we retract our own earlier claim that the headroom was exactly zero"
   becomes a plain statement of the finding: the headroom is +2.5 to +6.7 and it is of the same
   order as the noise floor, so a single-sample table cannot separate it from resampling.

WHAT SURVIVES UNCHANGED: every number. The correction is editorial, not numerical, and all four
verifiers continue to run against the records.""")

# --- How prominently does the paper currently carry the ledger? ---
print("\n" + "=" * 94)
print("HOW THE PAPER CURRENTLY FRAMES THEM")
print("=" * 94)
for name in ("docs/paper/main.md", "docs/records/contributions.md", "README.md", "DOCS.md"):
    path = ROOT / name
    if not path.exists():
        continue
    text = path.read_text(encoding="utf-8")
    hits = {}
    for word in ("retract", "withdraw", "wrongly", "wrong", "earlier version", "was wrong",
                 "we were wrong", "correction"):
        n = len(re.findall(word, text, re.IGNORECASE))
        if n:
            hits[word] = n
    total = sum(hits.values())
    print(f"\n  {name}: {total} correction-flavoured mentions")
    for w, n in sorted(hits.items(), key=lambda kv: -kv[1]):
        print(f"    {w:<16} {n}")
    # Where in the document does the retraction section sit?
    m = re.search(r"^##+ .*([Ww]ithdrawn|[Rr]etract).*$", text, re.MULTILINE)
    if m:
        frac = m.start() / len(text)
        print(f"    a withdrawn/retraction section begins at {frac:.0%} of the way through")
    else:
        print(f"    no withdrawn/retraction section heading")
