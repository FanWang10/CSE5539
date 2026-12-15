#!/usr/bin/env python3
"""Online adaptive runner with the uncertainty gate.

`run_experiment.py --mode adaptive` is offline by necessity: it groups questions by
allocated budget so each budget costs only one server launch, and a consequence is that it
cannot raise a question's budget after seeing low consensus, because that question has
already been left behind.

This runner is online. It processes one question at a time:

  1. probe at `--probe-budget`  -> thinking length and mean log-probability
  2. allocate `B_i` from the calibrated difficulty score
  3. draw up to `--samples` traces at `B_i`, stopping early once the vote share reaches
     `--tau` (and, with `--stop-signal consensus+entropy`, once the reasoning has also
     stabilised)
  4. **uncertainty gate**: if the final vote share is below `--tau-low` and `B_i` can be
     raised, escalate to the next budget in the grid and retry, up to `--max-escalations`
     times

The cost of that step 4 is server churn, because the thinking budget is a server-level flag
on this build. The runner therefore keeps a small LRU pool of servers and restarts one when
the required budget is not resident. `--pool 1` is the safe default on this machine: two
concurrent servers exhaust system RAM, which is what forced an earlier abort.

Every generation is appended to `generations.jsonl` as it completes, so an interrupted run
loses at most one trace.

    python -u scripts/run_adaptive_online.py --model r1-distill-7b --dataset math500 --limit 6
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grading  # noqa: E402
import models as model_registry  # noqa: E402
from reasoning_client import (  # noqa: E402
    REMOTE_DEFAULT_HOST, LlamaServer, generate, make_server_for, remote_enabled,
)
from run_experiment import (  # noqa: E402
    DATASETS, PROBE_BUDGET, allocate_budget, gold_of, load_dataset, question_of, select,
)


class ServerPool:
    """Keep at most `size` servers alive; restart when a different budget is needed.

    A restart costs roughly 10-15 s at this model size, which is the price of having the
    thinking budget as a server-level flag. `size=1` is deliberate: this machine has 30 GB
    of RAM and one resident 7B server already leaves only ~2.4 GB free.
    """

    def __init__(self, spec: dict, size: int = 1, verbose: bool = True):
        self.spec = spec
        # The remote host has exactly one scheduled task and one listening port, so a pool
        # larger than 1 cannot exist there: a budget change is always a restart. Saying so
        # here rather than silently accepting --pool 2 is the difference between a slow run
        # and a run that talks to the wrong budget.
        if remote_enabled() and size != 1:
            print(f"      [pool] remote host: forcing pool size 1 (was {size})", flush=True)
            size = 1
        self.size = max(1, size)
        self.verbose = verbose
        self.servers: collections.OrderedDict = collections.OrderedDict()
        self.launches = 0

    def get(self, budget: int) -> LlamaServer:
        if budget in self.servers:
            self.servers.move_to_end(budget)
            return self.servers[budget]

        while len(self.servers) >= self.size and self.servers:
            old_budget, old = self.servers.popitem(last=False)
            if self.verbose:
                print(f"      [pool] stopping server for B={old_budget}", flush=True)
            old.stop()
            time.sleep(6)

        if self.verbose:
            print(f"      [pool] starting server for B={budget}", flush=True)
        server = make_server_for(self.spec, budget)
        server.start()
        self.launches += 1
        self.servers[budget] = server
        return server

    def close(self):
        for budget, server in list(self.servers.items()):
            server.stop()
        self.servers.clear()


def mean_step_entropy(traces: list):
    values = [e for t in traces for e in (t.get("step_entropies") or [])]
    return (sum(values) / len(values)) if values else None


def settled(traces: list, args) -> bool:
    """Has the reasoning and the answers stabilised enough to stop sampling?"""
    top, share = grading.majority_answer([t["prediction"] for t in traces])
    if top is None or share < args.tau:
        return False
    if args.stop_signal == "consensus+entropy":
        entropy = mean_step_entropy(traces)
        return entropy is not None and entropy <= args.entropy_max
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=model_registry.PRIMARY)
    parser.add_argument("--dataset", default="math500", choices=sorted(DATASETS))
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--no-stratify", action="store_true")
    parser.add_argument("--samples", type=int, default=4)
    parser.add_argument("--probe-budget", type=int, default=PROBE_BUDGET)
    parser.add_argument("--alpha", type=float, default=0.75)
    parser.add_argument("--invert-length", dest="invert_length", action="store_true",
                        help="treat SHORT probe thinking as hard. NOT the default: the "
                             "calibration that suggested this direction was not statistically "
                             "established (permutation p>0.15 for every feature and run; see "
                             "scripts/test_signal_significance.py). Leave off unless a larger "
                             "calibration set establishes it")
    parser.add_argument("--no-invert-length", dest="invert_length", action="store_false",
                        help="use the intuitive direction (longer probe = harder); the default")
    parser.set_defaults(invert_length=False)
    parser.add_argument("--tau", type=float, default=0.75, help="stop sampling at this share")
    parser.add_argument("--tau-low", type=float, default=0.5,
                        help="below this final share, escalate the budget")
    parser.add_argument("--max-escalations", type=int, default=1)
    parser.add_argument("--stop-signal", choices=["consensus", "consensus+entropy"],
                        default="consensus")
    parser.add_argument("--entropy-max", type=float, default=0.5)
    parser.add_argument("--pool", type=int, default=1, help="concurrent servers; keep at 1 here")
    parser.add_argument("--remote", action="store_true",
                        help="run on the RTX 5090 box over SSH instead of locally. The pool is "
                             "forced to 1 there: one scheduled task, one port, so a budget "
                             "change is always a restart. Equivalent to CSE5539_REMOTE=1.")
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--max-tokens", type=int, default=16384)
    parser.add_argument("--answer-cap", type=int, default=3000)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--seed", type=int, default=5539)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    if args.remote:
        os.environ["CSE5539_REMOTE"] = "1"

    spec = model_registry.spec(args.model)
    if not spec["path"].exists():
        parser.error(f"model file missing: {spec['path']}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    folder = args.output or (ROOT / "results" / f"{stamp}_adaptiveonline_{args.model}_{args.dataset}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metadata.json").write_text(json.dumps({
        "mode": "adaptive-online", "model": args.model, "dataset": args.dataset,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "args": vars(args) | {"output": str(folder)},
        "model_spec": {k: str(v) for k, v in spec.items()},
        "python": platform.python_version(), "platform": platform.platform(),
        "remote": remote_enabled(),
        "remote_host": (os.environ.get("CSE5539_REMOTE_HOST") or REMOTE_DEFAULT_HOST)
                       if remote_enabled() else None,
        "note": "Online adaptive with the uncertainty gate; escalates the budget when the "
                "final vote share falls below tau_low.",
    }, indent=2) + "\n")

    rows = select(load_dataset(args.dataset), args.limit, not args.no_stratify, args.seed)
    grid = model_registry.budget_grid()
    print(f"output : {folder}")
    print(f"model  : {args.model}   questions: {len(rows)}")
    print(f"grid   : {grid}   samples<= {args.samples}   tau={args.tau}  tau_low={args.tau_low}")
    print(f"pool   : {args.pool} server(s)   invert_length={args.invert_length}", flush=True)
    if args.invert_length:
        print("WARNING: --invert-length uses a feature direction that the permutation test "
              "did NOT establish (p>0.15). Treat any result from this flag as exploratory.",
              flush=True)
    print(flush=True)

    pool = ServerPool(spec, size=args.pool)
    records = []
    started = time.time()

    def emit(record):
        with (folder / "generations.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    try:
        for position, row in enumerate(rows, 1):
            qid = str(row.get("id"))
            gold = gold_of(row, args.dataset)
            grade_as = DATASETS[args.dataset]["grade_as"]
            print(f"[{position}/{len(rows)}] id={qid[:20]} L{row.get('level')}", flush=True)

            # 1. probe
            probe_server = pool.get(args.probe_budget)
            probe = generate(probe_server, question_of(row), max_tokens=args.max_tokens,
                             temperature=args.temperature, answer_cap=args.answer_cap,
                             timeout=args.timeout)
            probe_record = {"dataset": args.dataset, "id": qid, "level": row.get("level"),
                            "gold": gold, "phase": "probe", "budget": args.probe_budget,
                            **probe.to_dict()}
            emit(probe_record)

            budget = allocate_budget(probe.to_dict(), grid, args.alpha, args.invert_length)
            print(f"      probe: reason={probe.reasoning_tokens} tok "
                  f"lp={None if probe.mean_logprob is None else round(probe.mean_logprob, 3)} "
                  f"-> B_i={budget}", flush=True)

            total_tokens = probe.completion_tokens
            total_reasoning = probe.reasoning_tokens
            total_content = probe.content_tokens
            total_seconds = probe.seconds

            escalations = 0
            final = None
            while True:
                server = pool.get(budget)
                traces = []
                stopped_early = False
                for _ in range(args.samples):
                    result = generate(server, question_of(row), max_tokens=args.max_tokens,
                                      temperature=args.temperature, answer_cap=args.answer_cap,
                                      timeout=args.timeout)
                    record = {"dataset": args.dataset, "id": qid, "level": row.get("level"),
                              "gold": gold, "phase": "adaptive", "budget": budget,
                              "escalation": escalations, **result.to_dict()}
                    traces.append(record)
                    emit(record)
                    total_tokens += result.completion_tokens
                    total_reasoning += result.reasoning_tokens
                    total_content += result.content_tokens
                    total_seconds += result.seconds
                    if len(traces) >= max(2, args.samples // 2) and settled(traces, args):
                        stopped_early = True
                        break

                top, share = grading.majority_answer([t["prediction"] for t in traces])
                entropy = mean_step_entropy(traces)
                correct = grading.grade(top, gold, grade_as)

                can_escalate = (share < args.tau_low
                                and escalations < args.max_escalations
                                and budget < grid[-1])
                print(f"      B={budget} traces={len(traces)}{'*' if stopped_early else ' '} "
                      f"share={share:.2f} entropy={None if entropy is None else round(entropy, 3)} "
                      f"ok={correct}{'  -> ESCALATE' if can_escalate else ''}", flush=True)

                if not can_escalate:
                    final = {"traces": len(traces), "share": share, "entropy": entropy,
                             "stopped_early": stopped_early,
                             "prediction": top, "correct": correct, "escalations": escalations}
                    break

                next_index = min(len(grid) - 1, grid.index(budget) + 1)
                budget = grid[next_index]
                escalations += 1

            chosen = {
                "dataset": args.dataset, "id": qid, "level": row.get("level"),
                "subject": row.get("subject"), "gold": gold,
                "phase": "adaptive_choice", "budget": budget,
                "prediction": final["prediction"], "correct": final["correct"],
                "consensus_share": final["share"], "traces": final["traces"],
                "stopped_early": final["stopped_early"], "escalations": final["escalations"],
                "final_step_entropy": final["entropy"],
                "probe_reasoning_tokens": probe.reasoning_tokens,
                "completion_tokens": total_tokens, "reasoning_tokens": total_reasoning,
                "content_tokens": total_content, "seconds": round(total_seconds, 2),
                "stop_signal": args.stop_signal, "ablation": "online-gate",
            }
            records.append(chosen)
            emit(chosen)
    finally:
        pool.close()

    done = [r for r in records if not r.get("error")]
    summary = {
        "config": vars(args) | {"output": str(folder)},
        "elapsed_seconds": round(time.time() - started, 1),
        "server_launches": pool.launches,
        "overall": {
            "n": len(done),
            "accuracy": statistics.mean(bool(r["correct"]) for r in done) if done else 0.0,
            "tok_per_query": statistics.mean(r["completion_tokens"] for r in done) if done else 0.0,
            "tok_per_trace": (statistics.mean(r["completion_tokens"] / max(r["traces"], 1)
                                              for r in done) if done else 0.0),
            "mean_traces": statistics.mean(r["traces"] for r in done) if done else 0.0,
            "mean_reasoning": statistics.mean(r["reasoning_tokens"] for r in done) if done else 0.0,
            "mean_content": statistics.mean(r["content_tokens"] for r in done) if done else 0.0,
            "escalation_rate": (statistics.mean(1 if r["escalations"] else 0 for r in done)
                                if done else 0.0),
            "early_stop_rate": (statistics.mean(1 if r["stopped_early"] else 0 for r in done)
                                if done else 0.0),
        },
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    overall = summary["overall"]
    print(f"\n=== online adaptive on {args.dataset} ({args.model}) ===")
    if overall["n"]:
        print(f"  n={overall['n']}  accuracy={overall['accuracy']:.1%}  "
              f"tok/query={overall['tok_per_query']:.0f}  traces={overall['mean_traces']:.1f}")
        print(f"  early_stop={overall['early_stop_rate']:.0%}  "
              f"escalation={overall['escalation_rate']:.0%}  "
              f"server_launches={pool.launches}")
    print(f"\nwrote {folder}")


if __name__ == "__main__":
    main()
