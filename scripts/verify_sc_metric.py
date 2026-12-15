"""Verify the SC majority-vote accounting: does the analyzer match an independent recount?

The earlier number for SC@N was computed by taking the last trace's correctness, which is
not the majority-vote outcome. This recount is written independently of analyze.py so the
two must agree for the metric to be trustworthy.
"""
import json
import statistics
from pathlib import Path
from collections import Counter, OrderedDict

import sys
sys.path.insert(0, "scripts")
from grading import normalize, grade  # noqa: E402
import run_index  # noqa: E402

for folder in [f for f in run_index.run_dirs(Path("results")) if "_sc_" in f.name]:
    rows = [json.loads(l) for l in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    groups = OrderedDict()
    for r in rows:
        groups.setdefault(str(r["id"]), []).append(r)

    last_trace_correct, majority_correct, costs = [], [], []
    for key, recs in groups.items():
        gold = recs[0]["gold"]
        ds = "gsm8k" if "gsm8k" in folder.name else "math"
        votes = Counter(normalize(r["prediction"]) for r in recs if r.get("prediction"))
        if votes:
            top = votes.most_common(1)[0][0]
        else:
            top = None
        majority_correct.append(grade(top, gold, ds))
        last_trace_correct.append(bool(recs[-1]["correct"]))
        costs.append(sum(r.get("completion_tokens", 0) for r in recs))

    print(f"\n{folder.name}")
    print(f"  questions            : {len(groups)}")
    print(f"  last-trace accuracy  : {statistics.mean(last_trace_correct):.1%}   <- the old, wrong metric")
    print(f"  MAJORITY-VOTE accuracy: {statistics.mean(majority_correct):.1%}   <- correct for SC@N")
    print(f"  mean tokens/question : {statistics.mean(costs):,.0f}")
    print(f"  mean traces/question : {statistics.mean(len(r) for r in groups.values()):.1f}")
