#!/usr/bin/env python3
"""Experiment runner for all four decoding strategies.

Modes
-----
``greedy``   single trace, no thinking budget, forced commitment unavailable.
``fixed``    one thinking budget B applied to every question (the baseline our method
             has to beat). Accepts a comma-separated list, run in ascending order so
             the server for each budget is launched only once.
``sc``       self-consistency: N traces at a fixed budget, majority vote.
``adaptive`` the proposed method. Two phases, because the thinking budget is a
             server-level flag and each distinct budget costs a server launch:
               Phase 1  probe every question at a generous budget, measuring the
                        probe's thinking length and mean log-probability.
               Phase 2  group questions by their allocated budget and run them
                        group by group with prefix-consensus early stopping.

The probe is charged to the reported token cost, so the adaptive numbers are not
flattered by hiding overhead.

    python -u scripts/run_experiment.py --mode fixed --dataset math500 --budgets 1024,4096 --limit 8
    python -u scripts/run_experiment.py --mode adaptive --dataset math500 --limit 8
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import platform
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grading  # noqa: E402
from forced_budget import generate_budgeted  # noqa: E402
import models as model_registry  # noqa: E402
from reasoning_client import (  # noqa: E402
    REMOTE_DEFAULT_HOST, Generation, LlamaServer, RemoteSetupError, ServerDied, generate,
    make_server_for, remote_enabled, server_url_override, server_model_override,
)

DATA = ROOT / "data"

DATASETS = {
    "math500": {"file": "math500_test.jsonl", "answer_key": "answer",
                "level_key": "level", "subject_key": "subject", "grade_as": "math"},
    "gsm8k": {"file": "gsm8k_test.jsonl", "answer_key": "answer",
              "level_key": None, "subject_key": None, "grade_as": "gsm8k"},
    "gsm8k_platinum": {"file": "gsm8k_platinum.jsonl", "answer_key": "answer",
                       "level_key": None, "subject_key": None, "grade_as": "gsm8k_platinum"},
    "amc23": {"file": "amc23.jsonl", "answer_key": "answer",
              "level_key": None, "subject_key": "subject", "grade_as": "amc23"},
    "aime2024": {"file": "aime2024.jsonl", "answer_key": "answer",
                 "level_key": None, "subject_key": "subject", "grade_as": "aime"},
    "aime_validation": {"file": "aime_validation.jsonl", "answer_key": "answer",
                        "level_key": None, "subject_key": "subject", "grade_as": "aime"},
    # aime2024 (30) + aime_validation (90, AI-MO/aimo-validation-aime, AIME 2022-23). Built because
    # n=30 gives a ~33-point interval on this benchmark, which cannot resolve the roughly 7-point
    # effect a thinking budget costs there. IDs are prefixed by source so the splits cannot collide.
    "aime_combined": {"file": "aime_combined.jsonl", "answer_key": "answer",
                      "level_key": None, "subject_key": "subject", "grade_as": "aime"},
    "strategyqa": {"file": "strategyqa.jsonl", "answer_key": "answer",
                   "level_key": None, "subject_key": "subject", "grade_as": "strategyqa"},
}

# The thinking budget the difficulty estimator uses by default.
PROBE_BUDGET = 4096

# The `sysbudget` prompt: tell the model, in a system message, how long its reasoning is allowed to
# be, and MEASURE whether it complies. This is BudgetThinker's mechanism (arXiv:2508.17196) WITHOUT
# their training: they inject a budget marker and fine-tune the model to honor it; we inject the
# same kind of marker and train nothing, which is the cheapest way to find out how much of their
# result comes from the marker and how much from the training.
#
# It is a different experiment from `selfbudget`, and the difference is the whole point:
#   selfbudget  asks the model to CHOOSE a number, then applies it as a server-side cap. It failed
#               outright (0/13, 0/20 parseable) so the cap was never exercised.
#   sysbudget   GIVES the model a number in the system role and never caps it. Compliance is
#               therefore measurable directly as reasoning_tokens against the requested value, and
#               a model that ignores the instruction is a result rather than a parse failure.
#
# The requested value must NOT be anchored by an example: the earlier selfbudget templates contained
# a literal `<budget>1536</budget>` and the model copied it - and copied the example's ANSWER too -
# for four of four parsed items. So the only number in this prompt is the one we intend to test.
SYSBUDGET_TEMPLATE = (
    "You are a careful mathematical reasoner. Think step by step, but keep your reasoning to at "
    "most {budget} tokens, then give the final answer. Question: {question}"
)

# The control: identical wording, identical system role, with the budget clause REMOVED. Without it
# a difference between arms could be the system role itself rather than the number in it - the same
# missing-control error as comparing a system-prompt arm against a no-prompt baseline.
SYSBUDGET_CONTROL_TEMPLATE = (
    "You are a careful mathematical reasoner. Think step by step, then give the final answer. "
    "Question: {question}"
)


# The `selfbudget` prompt. Two variants, and which one was used is recorded in the metadata,
# because the experiment is only interpretable if it is clear WHOSE wording produced the result.
#
# VARIANT A - SelfBudgeter's template transcribed VERBATIM from their Figure 3
# (arXiv:2505.11274). This is the default, because the arm is specified as "原文照搬": use their
# wording unchanged. A paraphrase would make a negative result ambiguous - it would not be clear
# whether the failure was the absence of training or the change of prompt.
#
# PLACEMENT is not cosmetic. In their Figure 3 the text ends with "Question: " and is therefore
# PREPENDED to the question, not passed as a system role. That matters here because R1-Distill-Qwen
# models are served through a chat template with no system role, so a system message is either
# dropped or folded in unpredictably. `prepend` is the faithful option and the default; `system`
# exists as a flag so the difference can be measured rather than assumed.
SELFBUDGET_VERBATIM_TEMPLATE = (
    "Answer the given question. You should first estimate the total number of tokens you will "
    "need to answer this question based on its difficulty. Then you think about the reasoning "
    "process in the mind and provide the user with the answer. The token budget and whole "
    "solution are enclosed within <budget></budget> and <solution> </solution> tags, "
    "respectively, i.e., <budget> token budget here, just an integer </budget><solution> solution "
    "here, please output the final answer within \\boxed{} </solution>.\n\nQuestion: "
)

# The same template with an explicit instruction line prepended, because the verbatim one alone
# produced a 0/13 parse rate: the model answered the question and never emitted a <budget> tag.
#
# DIAGNOSIS, and it is about placement rather than wording. R1-Distill-Qwen is served through a chat
# template with NO system role, so `prepend` puts this text in the USER turn immediately before the
# question. A model that sees prose ending in "Question: ..." reads the prose as CONTEXT for a
# question it should answer directly, not as an output format it should adopt. The instruction
# therefore has to be unmistakably an instruction.
#
# Kept as a separate constant so the two are compared rather than one silently replacing the other:
# a negative result from the verbatim form is a finding about their prompt, and a positive result
# from this form is a finding about what the prompt was missing.
SELFBUDGET_INSTRUCTED_TEMPLATE = (
    "FIRST estimate how many tokens of internal reasoning you will need for the problem below, "
    "based on its difficulty, and WRITE THAT NUMBER DOWN as an integer inside <budget></budget> "
    "tags. Only then solve the problem, and write your final answer inside \\boxed{}.\n\n"
    "The estimate must be YOUR OWN judgement for THIS problem: harder problems need larger "
    "numbers, easier ones smaller. Do not reuse the same number for every problem.\n\n"
    "Required output format - the angle brackets and slash are literal characters:\n"
    "  <budget>{a number you choose}</budget>\n"
    "  ... your reasoning ...\n"
    "  \\boxed{{your answer}}\n\n"
) + SELFBUDGET_VERBATIM_TEMPLATE

# DEFECTS THAT PRODUCED THE TWO CONSTANTS ABOVE, kept because both are easy to reintroduce.
#
# DEFECT 1 - a concrete number in a format example gets COPIED. The first instructed variant showed
# "<budget>1536</budget> ... Therefore the answer is \boxed{42}". The model reproduced 1536 for 4 of
# 4 parsed questions (min = median = max = 1536, one distinct value) AND wrote \boxed{42}, the
# EXAMPLE's answer, for a problem whose gold answer was \sqrt{51} - so the record also scored wrong
# for a reason unrelated to budgeting. A worked example with real content is a few-shot
# demonstration, and this model treats a demonstration as a template to fill in. The placeholders
# above remove both the number and the answer.
#
# DEFECT 2 - the verbatim template alone yields a 0/13 parse rate. Its text ends with "Question: ",
# and R1-Distill-Qwen has no system role, so the template lands in the user turn immediately before
# the problem. The model reads prose ending in "Question: " as CONTEXT for a question to answer
# directly, not as an output format to adopt: it reasons normally and answers without a tag.
# SelfBudgeter's template assumes a system prompt and a model fine-tuned to the format; we have
# neither. The "FIRST ... WRITE THAT NUMBER DOWN" line makes it an instruction, and even then only
# 4/15 complied - which is itself the measurement about what an untrained prompt is worth.

# VARIANT B - our own minimal phrasing. Kept only as a comparison, never as the headline.
#
# Two deliberate departures from their template, both researcher degrees of freedom:
#   - we ask for the thinking budget rather than "the total number of tokens", since the budget we
#     apply bounds the thinking channel;
#   - we do not require a <solution> wrapper. Their tag bounds the answer channel, which our
#     extraction does not need, and a required wrapper the model might omit would turn a
#     formatting failure into an apparent accuracy failure.
SELFBUDGET_MINIMAL_TEMPLATE = (
    "You will be asked a question. Before answering, estimate how many tokens of internal "
    "reasoning you will need to answer it correctly, based on its difficulty. State that number "
    "as an integer enclosed in <budget></budget> tags. Then work through the problem and give "
    "your final answer in \\boxed{}.\n\n"
    "Required format - the angle brackets and slash are literal characters:\n"
    "  <budget>{a number you choose}</budget>\n"
    "  ... your working ...\n"
    "  \\boxed{{your answer}}\n\n"
    "The number must be your own estimate for the specific question, not a fixed value."
)


def build_fewshot_budget_prompt(question: str, exemplars: list, k: int) -> str:
    """Prepend k worked examples that show the budget-then-solve format.

    This sits BETWEEN the untrained zero-shot prompt and LoRA fine-tuning, and on cost grounds it
    must be tried first: it needs no gradient step, no training library, and no second model. If
    the model can emit a usable budget once it has seen the format demonstrated, then training is
    not what the pretrained behaviour was missing.

    The exemplar budget values are PLACEHOLDERS, not measurements, and that is deliberate. We do
    not have the model's unconstrained length for every candidate exemplar, and inventing numbers
    and presenting them as measurements would be exactly the kind of unreported fabrication this
    project keeps finding. The few-shot signal here is the FORMAT and the idea that the budget
    varies with difficulty; where the number comes from is the model's job. The values are chosen
    to be plausibly spread so the model does not anchor on one figure, and this caveat is recorded
    in the metadata as `fewshot_budget_values=placeholder`.
    """
    if k <= 0 or not exemplars:
        return question
    blocks = []
    for ex in exemplars[:k]:
        budget = ex.get("placeholder_budget") or 1024
        blocks.append(
            f"Question: {ex.get('question', '').strip()}\n"
            f"<budget>{budget}</budget><solution> {ex.get('answer_text', '').strip()} "
            f"\\boxed{{{ex.get('answer', '')}}} </solution>")
    body = "\n\n".join(blocks)
    return ("Here are examples of how to answer, showing the estimated budget first.\n\n"
            f"{body}\n\nNow answer this question.\n\nQuestion: {question}")


def fewshot_exemplars(model: str, dataset: str, rows: list, k: int) -> list:
    """Up to k exemplars with MEASURED budget values, drawn from questions this arm is not scored on.

    The budget shown in an example must be a real unconstrained length for this model, taken from an
    existing greedy run. Inventing it would make any positive result unattributable: a model that
    anchors on a plausible-looking number is not estimating anything. If there is no greedy run, this
    returns [] and the caller records the shortfall rather than silently substituting a guess.

    Exclusion is by question id, so the scored questions are never also shown as examples.
    """
    scored = {str(r.get("id")) for r in rows}
    measured = {}
    root = Path(__file__).resolve().parents[1]
    for folder in sorted((root / "results").iterdir()):
        if not folder.is_dir() or (folder / "REJECTED.md").exists():
            continue
        meta_path = folder / "metadata.json"
        gen_path = folder / "generations.jsonl"
        if not (meta_path.exists() and gen_path.exists()):
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        # Prefer the unbudgeted arm: its reasoning length IS the unconstrained length.
        if meta.get("mode") not in ("greedy",):
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in gen_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            qid = str(r.get("id"))
            length = r.get("reasoning_tokens") or 0
            if qid in scored or length <= 0:
                continue
            # Keep the first measurement per question so a later resume cannot shift it.
            measured.setdefault(qid, {"id": qid, "placeholder_budget": int(length),
                                      "question": r.get("question") or "",
                                      "answer": r.get("gold") or "",
                                      "answer_text": ""})
    picked = sorted(measured.values(), key=lambda e: e["placeholder_budget"])
    if not picked:
        return []
    # Restrict to a REALISTIC band. The measured unbudgeted lengths run from ~100 to ~16,000
    # tokens, but the extremes are unrepresentative: showing a 115-token exemplar for a genuine
    # derivation teaches the model that very small numbers are acceptable, and the de-anchored
    # instructed run already produced two estimates below 64, which the parser rejects as
    # unusable. Demonstrating the format is the point; demonstrating implausible values is not.
    band = [e for e in picked if 400 <= e["placeholder_budget"] <= 12000]
    if len(band) >= k:
        picked = band
    if len(picked) > k:
        step = (len(picked) - 1) / max(k - 1, 1)
        picked = [picked[round(i * step)] for i in range(k)]
    return picked[:k]


def load_dataset(name: str) -> list:
    spec = DATASETS[name]
    path = DATA / spec["file"]
    if not path.exists():
        raise FileNotFoundError(f"dataset not prepared: {path}. Run prepare_data.py / ingest_datasets.py")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for index, row in enumerate(rows):
        row.setdefault("id", str(index))
        row["_dataset"] = name
    return rows


def select(rows: list, limit: int, stratified: bool, seed: int) -> list:
    """Deterministic selection. Stratified sampling keeps the MATH level range intact."""
    if not limit or limit >= len(rows):
        return list(rows)
    if not stratified:
        step = max(1, len(rows) // limit)
        return [rows[i * step] for i in range(limit)]

    by_level = collections.defaultdict(list)
    for row in rows:
        by_level[row.get("level")].append(row)
    if len(by_level) <= 1:
        step = max(1, len(rows) // limit)
        return [rows[i * step] for i in range(limit)]

    picked, levels = [], sorted(by_level, key=lambda x: (x is None, x))
    per_level = max(1, limit // len(levels))
    for level in levels:
        pool = by_level[level]
        step = max(1, len(pool) // per_level)
        picked.extend(pool[i * step] for i in range(min(per_level, len(pool))))
    return picked[:limit] if len(picked) >= limit else picked


def question_of(row: dict) -> str:
    return row.get("question") or row.get("problem") or ""


def gold_of(row: dict, name: str):
    return row.get(DATASETS[name]["answer_key"])


def run_generation(server, row, name, args, budget, prefill=None, system_prompt=None):
    if getattr(args, "budget_mode", "server") != "server" and prefill is None:
        # Client-side budget (forced_budget.py). The server itself runs unbudgeted.
        result = generate_budgeted(
            server, question_of(row), budget,
            mode=args.budget_mode if budget is not None and budget > 0 else "cap",
            system_prompt=system_prompt if system_prompt is not None else args.system_prompt,
            temperature=args.temperature, answer_tokens=args.answer_tokens,
            max_think_tokens=args.max_tokens, wait_text=args.wait_text.encode().decode("unicode_escape"),
            max_waits=args.max_waits, timeout=args.timeout,
            cut_at=args.cut_at, max_backoff=args.max_backoff,
            exit_text=args.exit_text.encode().decode("unicode_escape"),
        )
    else:
        result = generate(
            server, question_of(row),
            system_prompt=system_prompt if system_prompt is not None else args.system_prompt,
            max_tokens=args.max_tokens, temperature=args.temperature,
            answer_cap=args.answer_cap, want_logprobs=not args.no_logprobs,
            timeout=args.timeout, prefill=prefill,
        )
    grade_as = DATASETS[name]["grade_as"]
    prediction = grading.extract_answer(result.content, grade_as)
    if prediction is None and result.reasoning:
        # Forced commitment sometimes lands the answer in the thinking channel.
        prediction = grading.extract_answer(result.reasoning, grade_as)
    record = {
        "dataset": name, "id": str(row.get("id")), "level": row.get("level"),
        "subject": row.get("subject"), "gold": gold_of(row, name),
        "prediction": prediction,
        "correct": grade(result=result, prediction=prediction, gold=gold_of(row, name), name=name),
        "budget": budget,
        **result.to_dict(),
    }
    return record


def generate_checked(server, row, name, args, budget, prefill=None, system_prompt=None):
    """One generation, with a dead-server check around it.

    Two distinct ways this arm has been lost, both measured on 2026-10-03, and both turn what
    should be an abort into something that looks like a result:

    1. The server dies and the record carries an error. Written out unchanged that record is
       counted as a wrong answer -- fourteen of them read as fourteen model failures, i.e. the
       arm would have reported ~43% accuracy. Raising ServerDied aborts instead.

    2. The TRANSPORT dies (the host rebooted, sshd stopped answering) while the server process
       itself is genuinely unknown. `RemoteLlamaServer.is_alive()` is deliberately conservative
       here -- a failed probe must not be read as "the server died" -- so it answers True, and
       check 1 never fires. The arm then grinds through every remaining question writing error
       records and finally announces ARM COMPLETE. The consecutive-error guard below catches
       that without needing to distinguish which layer failed: a model does not fail three
       times in a row at the transport.

    Same failure shape the project keeps meeting (HANDOFF 3): a plausible aggregate that
    disagrees with its own per-question records.
    """
    record = run_generation(server, row, name, args, budget, prefill=prefill,
                             system_prompt=system_prompt)

    if not record.get("error"):
        server.consecutive_errors = 0
        return record

    if not server.is_alive():
        raise ServerDied(
            f"llama-server is gone after a failed generation on question "
            f"{row.get('id')}: {record['error']}")

    server.consecutive_errors = getattr(server, "consecutive_errors", 0) + 1
    limit = getattr(args, "max_consecutive_errors", 3)
    if limit and server.consecutive_errors >= limit:
        raise ServerDied(
            f"{server.consecutive_errors} consecutive failed generations up to question "
            f"{row.get('id')}, and the server still reports itself alive -- so the transport, "
            f"not the model, is failing. Last error: {record['error']}")

    return record


def stop_quietly(server):
    """Stop a server without letting cleanup replace the exception already in flight.

    These calls sit in ``finally:`` blocks, and Python discards the original exception if the
    finally block raises. On this host the original is usually ServerDied -- the one signal the
    whole abort-and-resume design depends on -- and losing it turns exit 3 into exit 1, which
    scripts/remote/run_remote_arm.ps1 reads as a permanent failure and stops retrying.
    RemoteLlamaServer.stop() is already best effort for the same reason; this is that rule
    applied to any server implementation, including one written later.
    """
    try:
        server.stop()
    except Exception as exc:
        print(f"      could not stop the server cleanly: {exc}", flush=True)


def grade(result: Generation, prediction, gold, name: str) -> bool:
    if result.error:
        return False
    return grading.grade(prediction, gold, DATASETS[name]["grade_as"])


_WRITE_LOCK = threading.Lock()


def write_record(folder: Path, record: dict):
    # The lock exists because --concurrency > 1 has several threads appending to generations.jsonl at
    # once. Each open("a")+write is two syscalls, so without it two traces can interleave mid-line and
    # produce a file that does not parse -- and a record file that fails to parse silently loses
    # whatever came out garbled. It costs nothing at concurrency 1, which is the default.
    with _WRITE_LOCK:
        with (folder / "generations.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def ask_concurrently(server, rows, args, budget, folder: Path, samples: int, report=None):
    """Ask every (question, sample) pair with up to ``args.concurrency`` requests in flight.

    ``samples`` is passed explicitly and MUST NOT be read from ``args.samples``. The two differ: the
    runner sets ``samples = 1 if args.mode != "sc" else args.samples``, because a fixed or greedy arm
    takes one trace per question even though ``--samples`` defaults to 4. Reading ``args.samples`` here
    made every fixed arm behind ``--concurrency > 1`` run FOUR samples per question -- 480 traces where
    120 were intended, four times the GPU time, and a denominator of "20/480" in the progress log that
    only showed up because it was checked against the question count.

    Returns ``{(row_index, sample_index): record_or_None}``.

    WHY THIS EXISTS. The runner used to ask one generation at a time, which is fine against a local
    llama-server because that serves one request anyway. It makes a cluster vLLM endpoint pointless:
    vLLM batches across CONCURRENT requests, so a single in-flight request gives it nothing to batch.
    Measured: the AIME self-consistency arm is 480 traces at ~10.5k tokens each -- 47.7 h on the local
    card, and still ~35 h SEQUENTIAL on an H100. Concurrency, not a bigger GPU, is what turns that
    into a few hours.

    A failed generation becomes ``None`` so one bad question cannot discard the traces that worked.
    The exception is ServerDied, which is collected and re-raised AFTER the pool drains: a dead server
    must abort the arm rather than be recorded as N model failures (that defect wrote 14 zero-token
    records that read as ~43% accuracy -- see scripts/test_remote_guards.py). Raising after the drain
    also leaves the records already written on disk, so --resume can pick the arm back up.
    """
    results: dict[tuple[int, int], dict | None] = {}
    lock = threading.Lock()
    death: list[BaseException] = []
    done = [0]

    work = [(i, row, sample)
            for i, row in enumerate(rows)
            for sample in range(samples)]

    def one(item):
        index, row, sample = item
        try:
            record = generate_checked(server, row, args.dataset, args, budget)
        except ServerDied as exc:
            with lock:
                death.append(exc)
            return
        except Exception as exc:  # noqa: BLE001 -- one question's failure is not the arm's failure
            print(f"  [{index + 1}/{len(rows)}] {row.get('id')} sample {sample} ERROR {exc}",
                  flush=True)
            with lock:
                results[(index, sample)] = None
            return
        write_record(folder, record)
        with lock:
            results[(index, sample)] = record
            done[0] += 1
            if report and done[0] % 20 == 0:
                print(f"  {done[0]}/{len(work)} traces written", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        list(pool.map(one, work))

    if death:
        raise ServerDied(f"{len(death)} generation(s) died with the server") from death[0]
    return results


def load_completed(folder: Path):
    """Existing per-question records for --resume, plus the set of finished (budget, id).

    Only meaningful where one trace IS the question record, i.e. ``greedy`` and ``fixed``
    (samples == 1). For ``sc`` and ``adaptive`` a question owns several trace records and the
    summary is built from a synthesised per-question record, so re-deriving that from a
    partial file is not safe -- those modes refuse to resume instead of guessing.

    Records carrying an ``error`` or zero completion tokens are deliberately NOT counted as
    finished, and are also left out of the returned ``records``. That is the whole point: a
    question the runner failed to ask must be asked again, not inherited as a model failure.
    (The failed record stays in ``generations.jsonl`` as evidence; it is simply not fed to the
    summary, where it would double-count against the successful retry.)
    """
    path = folder / "generations.jsonl"
    records, done = [], set()
    if not path.exists():
        return records, done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("error") or not record.get("completion_tokens"):
            continue
        records.append(record)
        done.add((record.get("budget"), str(record.get("id"))))
    return records, done


def summarize(records: list) -> dict:
    done = [r for r in records if not r.get("error")]
    if not done:
        return {"n": 0}
    tokens = [r["completion_tokens"] for r in done]
    # Trace count differs by mode (1 for greedy/fixed, N for sc/adaptive), so it must be
    # reported alongside totals: a total-token comparison across modes with different
    # trace counts is not apples-to-apples.
    traces = [r.get("traces") or 1 for r in done]
    summary = {
        "n": len(done),
        "errors": len(records) - len(done),
        "accuracy": statistics.mean(bool(r["correct"]) for r in done),
        "mean_traces": statistics.mean(traces),
        "mean_completion_tokens": statistics.mean(tokens),
        "mean_tokens_per_trace": statistics.mean(
            r["completion_tokens"] / max(r.get("traces") or 1, 1) for r in done),
        "mean_reasoning_tokens": statistics.mean(r["reasoning_tokens"] for r in done),
        "mean_content_tokens": statistics.mean(r["content_tokens"] for r in done),
        "mean_seconds": statistics.mean(r["seconds"] for r in done),
        "answered_rate": statistics.mean(1 if r["content_tokens"] > 0 else 0 for r in done),
        "length_finish_rate": statistics.mean(1 if r["finish_reason"] == "length" else 0 for r in done),
        "answer_cap_rate": statistics.mean(1 if r.get("truncated_by_answer_cap") else 0 for r in done),
        "early_stop_rate": statistics.mean(1 if r.get("stopped_early") else 0 for r in done
                                           if "stopped_early" in r) if any("stopped_early" in r for r in done) else None,
    }
    for label, subset in (("correct", [r for r in done if r["correct"]]),
                          ("incorrect", [r for r in done if not r["correct"]])):
        if subset:
            summary[f"{label}_mean_tokens"] = statistics.mean(r["completion_tokens"] for r in subset)

    by_level = collections.defaultdict(list)
    for record in done:
        if record.get("level") is not None:
            by_level[record["level"]].append(record)
    if by_level:
        summary["by_level"] = {
            str(level): {
                "n": len(rows),
                "accuracy": statistics.mean(bool(r["correct"]) for r in rows),
                "mean_completion_tokens": statistics.mean(r["completion_tokens"] for r in rows),
                "mean_reasoning_tokens": statistics.mean(r["reasoning_tokens"] for r in rows),
            }
            for level, rows in sorted(by_level.items(), key=lambda kv: kv[0])
        }
    return summary


def make_server(spec: dict, budget: int, ctx: int = None) -> LlamaServer:
    # ctx can be overridden for experiments that need a longer window than the registry
    # default. On AIME the 16k default truncates 37% of unbudgeted generations, so testing
    # the truncation question requires 32k - which measures ~10.9 GB, over the self-imposed
    # 10 GB cap but under the 12 GB the card physically has.
    #
    # With --remote (or CSE5539_REMOTE=1) this returns a RemoteLlamaServer on the RTX 5090
    # instead. Every call site is identical either way, so a suite can be moved across
    # machines without touching the experiment logic.
    # A client-side budget (--budget-mode cap/force) needs the server itself to be unbudgeted.
    if _CLIENT_BUDGET[0]:
        budget = -1
    return make_server_for(spec, budget, ctx=ctx)


_CLIENT_BUDGET = [False]


def allocate_budget(probe: dict, grid: list, alpha: float, invert_length: bool = False) -> int:
    """Training-free difficulty allocation from the probe rollout.

    Both signals are normalized before mixing so neither dominates by scale alone.

    ``invert_length`` matters and is not a guess. Calibration (scripts/calibrate.py) measured
    that probe thinking length ranks *solvable* questions HIGHER than unsolvable ones
    (AUC 0.238, i.e. strongly inverted), so the intuitive "longer probe = harder" reading is
    wrong on this data and allocating more budget to long probes wastes compute on questions
    the model already handles. Default is off so the intuitive behaviour stays the baseline;
    pass --invert-length to use the calibrated direction.
    """
    length = probe.get("reasoning_tokens") or 0
    mean_logprob = probe.get("mean_logprob")
    length_score = min(1.0, length / max(PROBE_BUDGET, 1))
    if invert_length:
        length_score = 1.0 - length_score
    confidence_score = 0.0 if mean_logprob is None else max(0.0, min(1.0, (mean_logprob + 2.0) / 2.0))
    difficulty = alpha * length_score + (1 - alpha) * (1 - confidence_score)
    index = min(len(grid) - 1, max(0, int(round(difficulty * (len(grid) - 1)))))
    return grid[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True,
                        choices=["greedy", "fixed", "sc", "adaptive", "selfbudget", "sysbudget"])
    parser.add_argument("--model", default=model_registry.PRIMARY)
    parser.add_argument("--dataset", default="math500", choices=sorted(DATASETS))
    parser.add_argument("--limit", type=int, default=8, help="questions to run (0 = all)")
    parser.add_argument("--no-stratify", action="store_true")
    parser.add_argument("--budgets", default="1024,2048,4096", help="fixed mode budget grid")
    parser.add_argument("--budget", type=int, default=2048, help="budget for sc mode")
    parser.add_argument("--samples", type=int, default=4, help="traces per question")
    parser.add_argument("--alpha", type=float, default=0.5, help="length vs confidence weight")
    parser.add_argument("--invert-length", action="store_true",
                        help="treat SHORT probe thinking as hard. Calibration measured probe "
                             "length as inverted (AUC 0.238), so this is the fitted direction")
    parser.add_argument("--tau", type=float, default=0.75,
                        help="consensus share needed to accept an early stop")
    parser.add_argument("--stop-signal", choices=["consensus", "consensus+entropy"],
                        default="consensus",
                        help="consensus: stop when the answer vote share reaches tau. "
                             "consensus+entropy: additionally require the thinking trace's mean "
                             "step entropy to be below --entropy-max, i.e. the reasoning itself "
                             "has stabilised. That is the step-level criterion the proposal "
                             "describes; plain consensus only looks at final answers")
    parser.add_argument("--entropy-max", type=float, default=0.5,
                        help="mean step entropy below which reasoning counts as stabilised")
    parser.add_argument("--budget-mode", choices=["server", "cap", "force"], default="server",
                        help="server: the engine's own budget flag (ceiling only, answer channel "
                             "bounded by --answer-cap characters; every result before 2026-11 used "
                             "this). cap: client-side ceiling with the answer capped at "
                             "--answer-tokens. force: s1-style budget forcing -- an early </think> is "
                             "replaced by --wait-text until the budget is spent")
    parser.add_argument("--answer-tokens", type=int, default=2048,
                        help="token cap on the answer channel in cap/force mode")
    parser.add_argument("--max-waits", type=int, default=32,
                        help="force mode: give up forcing after this many Waits on one question")
    parser.add_argument("--wait-text", default="\nWait",
                        help="force mode: text appended in place of an early </think> "
                             "(backslash escapes allowed)")
    parser.add_argument("--cut-at", choices=("hard", "boundary"), default="hard",
                        help="cap/force mode: close thinking exactly at the budget, or back off to "
                             "the last paragraph break within --max-backoff tokens")
    parser.add_argument("--max-backoff", type=int, default=128,
                        help="--cut-at boundary: most thinking tokens to drop to reach a break")
    parser.add_argument("--exit-text", default="",
                        help="cap/force mode: text inserted before </think> when the budget ends "
                             "the thinking (backslash escapes allowed)")
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--max-tokens", type=int, default=16384)
    parser.add_argument("--answer-cap", type=int, default=4000, help="character cap on the answer channel")
    parser.add_argument("--ctx", type=int, default=None,
                        help="override the registry context size (AIME at 16k truncates 37%%)")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--system-prompt", default=None,
                        help="default: none, since R1 distills should get the raw question")
    parser.add_argument("--no-logprobs", action="store_true")
    parser.add_argument("--max-consecutive-errors", type=int, default=3,
                        help="abort the arm after this many failed generations in a row, even "
                             "if the server still reports itself alive. Guards the case where "
                             "the TRANSPORT dies rather than the server: a failed liveness "
                             "probe is deliberately not read as 'the server died', so without "
                             "this the arm writes an error record per remaining question and "
                             "then announces ARM COMPLETE. 0 disables the check.")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--resume", action="store_true",
                        help="continue an interrupted arm in --output, skipping (budget, "
                             "question) pairs that already produced a real generation. "
                             "Supported for greedy and fixed only; sc and adaptive build a "
                             "synthesised per-question record from several traces and are "
                             "refused rather than guessed at. Pairs with the ServerDied abort: "
                             "a crashed arm exits 3 without a summary, and this is how it is "
                             "picked up again.")
    parser.add_argument("--seed", type=int, default=5539)
    parser.add_argument("--probe-budget", type=int, default=PROBE_BUDGET)
    parser.add_argument("--estimate-budget", type=int, default=8192,
                        help="selfbudget mode: the server budget for the ESTIMATION phase. Set it "
                             "generously enough that the model answers normally while emitting its "
                             "prediction, otherwise the cap truncates the very reasoning the "
                             "prediction is meant to anticipate. The APPLIED budget in phase 2 is "
                             "whatever the model predicts.")
    parser.add_argument("--budget-prompt-variant", choices=["verbatim", "instructed", "minimal"],
                        default="verbatim",
                        help="selfbudget mode: which prompt asks for the budget. 'verbatim' is "
                             "SelfBudgeter's Figure 3 template unchanged, which is what makes a "
                             "negative result attributable to the absence of training rather "
                             "than to our wording. 'minimal' is our own shorter phrasing.")
    parser.add_argument("--budget-prompt-placement", choices=["prepend", "system"],
                        default="prepend",
                        help="selfbudget mode: where the budget prompt goes. Their Figure 3 ends "
                             "with 'Question: ', i.e. the template belongs in the user turn, and "
                             "R1-Distill-Qwen is served through a chat template with no system "
                             "role - so 'prepend' is the faithful option. 'system' exists so the "
                             "difference is measured rather than assumed.")
    parser.add_argument("--budget-fewshot-k", type=int, default=0,
                        help="selfbudget mode: prepend K worked examples of the budget-then-solve "
                             "format. This sits between the zero-shot prompt and fine-tuning, and "
                             "on cost grounds must be tried first: no gradient step, no training "
                             "library. Exemplar budget values are taken from MEASURED "
                             "unconstrained lengths where available, never invented.")
    parser.add_argument("--remote", action="store_true",
                        help="run on the RTX 5090 box (192.168.3.68) over SSH instead of "
                             "launching a local llama-server. 32 GB and ~3x the decode rate, "
                             "so a suite costs a third of the wall clock and models the local "
                             "12 GB card cannot hold become available. Equivalent to "
                             "CSE5539_REMOTE=1.")
    parser.add_argument("--server-model", default=None,
                        help="the model id an external server serves (e.g. Qwen/Qwen3-4B). Only used "
                             "with --server-url. Without it the request sends our registry key, which "
                             "vLLM rejects with a 400 -- and because generate() stores that error on "
                             "the result instead of raising, the symptom is an empty arm that looks "
                             "like a broken reasoning parser. Cost two OSC jobs to notice.")
    parser.add_argument("--concurrency", type=int, default=1, metavar="N",
                        help="requests in flight at once (default 1 = the historical sequential "
                             "loop). Only affects the self-consistency arm. Set this when the "
                             "server can batch -- a cluster vLLM endpoint -- because a single "
                             "in-flight request gives vLLM nothing to batch and a 480-trace arm "
                             "then takes ~35 h even on an H100. Each trace is still one independent "
                             "sample at the same temperature, so the resulting records and the "
                             "consensus computation are identical; only the wall clock changes.")
    parser.add_argument("--server-url", default=None,
                        help="talk to an ALREADY-RUNNING OpenAI-style server at this URL "
                             "(e.g. http://127.0.0.1:8000/v1) instead of spawning a llama-server. "
                             "This is the OSC path: the batch job starts one vLLM process and every "
                             "arm talks to it. Equivalent to CSE5539_SERVER_URL. NOTE: such a "
                             "server has no server-side thinking-budget flag; the per-request "
                             "thinking_token_budget is sent instead, and the run states whether "
                             "that endpoint honours it.")
    parser.add_argument("--ablate", choices=["full", "alloc-only", "no-early-stop"],
                        default="full",
                        help="adaptive ablations: 'alloc-only' draws a single trace per "
                             "question to isolate per-question allocation from trace "
                             "consensus; 'no-early-stop' always draws all --samples traces")
    args = parser.parse_args()
    if args.budget_mode != "server":
        if args.mode not in ("greedy", "fixed", "sc"):
            parser.error("--budget-mode cap/force supports --mode greedy, fixed and sc only")
        _CLIENT_BUDGET[0] = True

    # One place decides local vs remote; make_server_for() reads this env var.
    if args.remote:
        os.environ["CSE5539_REMOTE"] = "1"
    # ...and the same for an external server. An explicit flag wins over the environment, but the
    # environment is left alone so the batch-job template can set it once for every arm in the job.
    if args.server_url:
        os.environ["CSE5539_SERVER_URL"] = args.server_url
    # The model NAME is separate from the URL: a vLLM endpoint serves an id like Qwen/Qwen3-4B and
    # answers 400 for anything else, and generate() turns that into an empty Generation rather than an
    # exception. Set it whenever --server-url points at a server that is not llama-server.
    if getattr(args, "server_model", None):
        os.environ["CSE5539_SERVER_MODEL"] = args.server_model
    using_external = server_url_override() is not None

    if args.model not in model_registry.REGISTRY:
        parser.error(f"unknown model {args.model}; known: {sorted(model_registry.REGISTRY)}")
    spec = model_registry.spec(args.model)
    # The local weights are only needed when WE spawn the server. On an external server the weights
    # live wherever that server put them, so requiring a local file would block every OSC run for a
    # reason that has nothing to do with the run.
    if not using_external and not spec["path"].exists():
        parser.error(f"model file missing: {spec['path']}")
    if using_external and args.mode in ("fixed", "adaptive", "sc") and args.budget_mode == "server":
        # The budget IS sent now, as the per-request field `thinking_token_budget`, which vLLM 0.23
        # honours ONLY when VLLM_USE_V2_MODEL_RUNNER=0. Measured on Cardinal: 176 completion tokens
        # unbudgeted against 76 at thinking_token_budget=64 on the same question.
        #
        # So the honest statement is conditional, and it must be, because the previous version of this
        # message said "recorded but NOT enforced" flatly -- which became FALSE the moment the field was
        # wired in, and would have told a reader the OSC arms were unbudgeted when they were not.
        v2 = os.environ.get("VLLM_USE_V2_MODEL_RUNNER", "").strip()
        if v2 == "0":
            budget_mode = "ENFORCED as thinking_token_budget"
        else:
            budget_mode = (f"recorded but NOT enforced -- thinking_token_budget needs "
                           f"VLLM_USE_V2_MODEL_RUNNER=0 (currently {v2 or 'unset'})")
        print(f"  NOTE: external server, budget {args.budgets} is {budget_mode}.", flush=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    mode_tag = args.mode if args.budget_mode == "server" else f"{args.mode}-{args.budget_mode}"
    folder = args.output or (ROOT / "results" / f"{stamp}_{mode_tag}_{args.model}_{args.dataset}")
    folder.mkdir(parents=True, exist_ok=True)

    rows = select(load_dataset(args.dataset), args.limit, not args.no_stratify, args.seed)

    # --limit 0 means ALL questions, and that default has now cost two runs. Both times the intent was
    # "the whole arm" and the effect was 4x the work: MATH500 has 500 questions where every published arm
    # here uses 120. In a batch job with a walltime cap the consequence is worse than wasted time --
    # records are written in question order, so a job killed partway covers questions 1..N, and a second
    # budget killed at a different N covers a DIFFERENT question set. The arms then stop being comparable,
    # which is precisely the confound a budget curve cannot survive.
    #
    # So the count is always stated, and a large one is called out. Not an error: running 500 questions is
    # legitimate. It is just never what was meant when the flag said 0.
    if args.limit == 0 and len(rows) > 200:
        print(f"  NOTE: --limit 0 selected ALL {len(rows)} questions of {args.dataset}. Arms in this "
              f"repository are usually run at --limit 120. If this is a walltime-capped batch job, a "
              f"partial run covers a PREFIX of the questions, so two arms killed at different points are "
              f"measured on different question sets and are not comparable.", flush=True)
    else:
        print(f"  questions selected: {len(rows)} (limit={args.limit})", flush=True)
    metadata = {
        "mode": args.mode, "model": args.model, "dataset": args.dataset,
        "questions": len(rows), "started_at": datetime.now(timezone.utc).isoformat(),
        "args": vars(args) | {"output": str(folder)},
        "model_spec": {k: str(v) for k, v in spec.items()},
        "python": platform.python_version(), "platform": platform.platform(),
        "remote": remote_enabled(),
        # The EFFECTIVE host, not the override. Recording only the environment variable leaves
        # every run without an explicit override looking host-less -- which is exactly the case
        # where you want to know which machine produced the records. This matters more than
        # usual here because a second agent shares this repository and also runs arms.
        "remote_host": (os.environ.get("CSE5539_REMOTE_HOST") or REMOTE_DEFAULT_HOST)
                       if remote_enabled() else None,
    }
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"output: {folder}\nquestions: {len(rows)}  model: {args.model}  mode: {args.mode}\n", flush=True)

    records = []
    started = time.time()
    skipped = set()
    if args.resume:
        if args.mode not in ("greedy", "fixed"):
            print(f"note: --resume is not supported for mode={args.mode} -- a question owns "
                  f"several trace records there, and the per-question record is synthesised "
                  f"from them, so re-deriving it from a partial file is not safe. Running "
                  f"without resume.", flush=True)
        else:
            records, skipped = load_completed(folder)
            print(f"resume: {len(records)} records already present, "
                  f"{len(skipped)} (budget, question) pairs already complete",
                  flush=True)

    if args.mode in ("greedy", "fixed", "sc"):
        budgets = [args.budget] if args.mode == "sc" else (
            [-1] if args.mode == "greedy" else [int(b) for b in args.budgets.split(",")])
        samples = 1 if args.mode != "sc" else args.samples
        for budget in sorted(budgets):
            label = "unbudgeted" if budget < 0 else str(budget)
            print(f"##### budget={label}  samples={samples} #####", flush=True)

            # An arm that is already complete must not need a server at all. Without this check
            # the runner starts llama-server before asking whether there is anything left to do,
            # so re-running a plan whose first arm finished long ago still tries to reach the
            # host -- and on 2026-10-06 that burned the entire 40-attempt retry budget (40 min)
            # doing nothing, while the same log lines said
            # "resume: 120 records already present, 120 ... already complete".
            #
            # Only meaningful under --resume: with no prior records, `skipped` is empty and
            # every question is pending, so the server is started as usual.
            pending = [r for r in rows if (budget, str(r.get("id"))) not in skipped]
            if skipped and not pending:
                print(f"  nothing left to do for this budget ({len(rows)}/{len(rows)} already "
                      f"complete); not starting a server", flush=True)
                continue

            server = make_server(spec, budget, args.ctx)
            try:
                server.start()
            except RemoteSetupError:
                # NOT a transient fault: the host is missing its llama.cpp runtime, its
                # launcher, or the model, and no amount of waiting changes that. Let it out
                # untouched so __main__ can exit 4 and the retry wrapper stops instead of
                # spending its whole attempt budget on a directory that will not reappear.
                raise
            except Exception as exc:
                # NOT a skip. A budget whose server never came up leaves its questions
                # unasked, and letting the arm fall through to the summary reports a
                # complete-looking result over a partial question set -- which is exactly how
                # a 7-question QwQ arm announced "ARM COMPLETE" on 2026-10-03 after the remote
                # host dropped off the network. Aborting is recoverable (--resume skips the
                # (budget, question) pairs that did finish); a false summary is not.
                raise ServerDied(f"server failed to start for budget {budget}: {exc}")
            try:
                # With --concurrency > 1 every (question, sample) pair is asked through a thread
                # pool, so a batching server actually has something to batch. At the default of 1
                # the loop below is the original sequential one, unchanged: that path is what every
                # published number in this repository was produced by, and it stays byte-identical.
                if args.concurrency > 1:
                    pending_rows = [(i, r) for i, r in enumerate(rows)
                                    if (budget, str(r.get("id"))) not in skipped]
                    gathered = ask_concurrently(server, [r for _, r in pending_rows],
                                                args, budget, folder, samples, report=True)
                    for position, (original_index, row) in enumerate(pending_rows, 1):
                        traces = [gathered[(local, s)]
                                  for local in range(len(pending_rows))
                                  for s in range(samples)
                                  if pending_rows[local][0] == original_index
                                  and gathered.get((local, s)) is not None]
                        traces = [t for t in traces if t is not None]
                        if not traces:
                            continue
                        if samples == 1:
                            chosen = traces[0]
                        else:
                            predictions = [t["prediction"] for t in traces]
                            top, share = grading.majority_answer(predictions)
                            chosen = dict(traces[0])
                            chosen.update({
                                "consensus_answer": top, "consensus_share": share,
                                "traces": len(traces),
                                "prediction": top,
                                "correct": grading.grade(top, chosen["gold"],
                                                         DATASETS[args.dataset]["grade_as"]),
                                "completion_tokens": sum(t["completion_tokens"] for t in traces),
                                "reasoning_tokens": sum(t["reasoning_tokens"] for t in traces),
                                "content_tokens": sum(t["content_tokens"] for t in traces),
                            })
                        records.append(chosen)
                        print(f"  [{position}/{len(pending_rows)}] "
                              f"{str(row.get('id'))[:22]:<22} tok={chosen['completion_tokens']:<6} "
                              f"ok={chosen['correct']}", flush=True)
                    continue
                for position, row in enumerate(rows, 1):
                    if (budget, str(row.get("id"))) in skipped:
                        continue
                    traces = []
                    for sample in range(samples):
                        try:
                            record = generate_checked(server, row, args.dataset, args, budget)
                        except ServerDied:
                            # MUST come before the broad handler. ServerDied is a RuntimeError,
                            # so a plain `except Exception` swallows it and the arm "completes"
                            # with a summary built from runner failures -- which is exactly what
                            # happened on the first attempt at this fix.
                            raise
                        except Exception as exc:
                            print(f"  [{position}/{len(rows)}] {row.get('id')} ERROR {exc}", flush=True)
                            continue
                        traces.append(record)
                        write_record(folder, record)
                    if not traces:
                        continue
                    if samples == 1:
                        chosen = traces[0]
                    else:
                        predictions = [t["prediction"] for t in traces]
                        top, share = grading.majority_answer(predictions)
                        chosen = dict(traces[0])
                        chosen.update({
                            "consensus_answer": top, "consensus_share": share,
                            "traces": len(traces),
                            "prediction": top,
                            "correct": grading.grade(top, chosen["gold"],
                                                     DATASETS[args.dataset]["grade_as"]),
                            "completion_tokens": sum(t["completion_tokens"] for t in traces),
                            "reasoning_tokens": sum(t["reasoning_tokens"] for t in traces),
                            "content_tokens": sum(t["content_tokens"] for t in traces),
                        })
                    records.append(chosen)
                    print(f"  [{position}/{len(rows)}] {str(row.get('id'))[:22]:<22} "
                          f"L{row.get('level')} tok={chosen['completion_tokens']:<6} "
                          f"ok={chosen['correct']} pred={str(chosen['prediction'])[:16]}", flush=True)
            finally:
                stop_quietly(server)
                time.sleep(6)

    elif args.mode == "adaptive":
        grid = model_registry.budget_grid()

        # Phase 1: one probe rollout per question. For the alloc-only ablation the probe IS
        # the trace: it is scored directly and its budget comes from its own rollout, so no
        # generation is wasted. For the full ablation the probe only sets B_i.
        alloc_only = args.ablate == "alloc-only"
        label = "allocator-only (probe doubles as the single trace)" if alloc_only else "probe"
        print(f"##### phase 1: {label} at budget={args.probe_budget} #####", flush=True)
        probes = {}
        server = make_server(spec, args.probe_budget, args.ctx)
        server.start()
        try:
            for position, row in enumerate(rows, 1):
                try:
                    record = generate_checked(server, row, args.dataset, args, args.probe_budget)
                except ServerDied:
                    raise                # see the note at the other call site
                except Exception as exc:
                    print(f"  probe {row.get('id')} ERROR {exc}", flush=True)
                    continue
                record["phase"] = "probe"
                record["allocated_budget"] = allocate_budget(record, grid, args.alpha, args.invert_length)
                write_record(folder, record)
                probes[str(row.get("id"))] = record
                print(f"  probe [{position}/{len(rows)}] {str(row.get('id'))[:20]:<20} "
                      f"reason={record['reasoning_tokens']:<5} "
                      f"lp={record['mean_logprob'] if record['mean_logprob'] is None else round(record['mean_logprob'], 3)} "
                      f"-> B_i={record['allocated_budget']}", flush=True)
        finally:
            stop_quietly(server)
            time.sleep(6)

        # Phase 2: group by allocated budget, run each group with one server.
        groups = collections.defaultdict(list)
        for row in rows:
            probe = probes.get(str(row.get("id")))
            if probe is None:
                continue
            groups[allocate_budget(probe, grid, args.alpha, args.invert_length)].append(row)

        print(f"\n##### phase 2: allocation -> "
              f"{ {b: len(g) for b, g in sorted(groups.items())} } #####", flush=True)

        stable_traces = max(2, args.samples // 2)
        # 'alloc-only' draws a single trace and disables early stopping, which is what makes
        # it a clean attribution test: any difference from fixed-B is allocation, and any
        # difference from the full arm is the probe plus trace consensus. 'no-early-stop'
        # keeps the probe and consensus but always draws all samples.
        samples_per_question = 1 if alloc_only else args.samples
        early_stop_enabled = args.ablate == "full"
        print(f"ablation={args.ablate}  samples/question={samples_per_question}  "
              f"early_stop={'on' if early_stop_enabled else 'off'}", flush=True)

        for budget in sorted(groups):
            print(f"\n--- budget={budget}  questions={len(groups[budget])} ---", flush=True)
            server = make_server(spec, budget, args.ctx)
            server.start()
            try:
                for position, row in enumerate(groups[budget], 1):
                    probe = probes[str(row.get("id"))]
                    traces = []
                    stopped_early = False
                    stopped_on = None
                    reused_probe = False
                    try:
                        for _ in range(samples_per_question):
                            # Reuse the probe when it already ran at this exact budget: it is
                            # a valid trace for this question and regenerating would both
                            # waste compute and make the alloc-only arm cost more than the
                            # allocation it is meant to isolate. This only fires when
                            # --probe-budget is at or below the allocated budget; at a higher
                            # probe budget NOTHING is reused and the arm degenerates into a
                            # fixed-budget run. The summary reports the reuse count so that
                            # degeneration cannot go unnoticed.
                            if alloc_only and not traces and probe.get("budget") == budget:
                                record = probe
                                reused_probe = True
                            else:
                                record = generate_checked(server, row, args.dataset, args, budget)
                                record["phase"] = "adaptive"
                                record["ablation"] = args.ablate
                                write_record(folder, record)
                            traces.append(record)
                            if early_stop_enabled and len(traces) >= stable_traces:
                                top, share = grading.majority_answer([t["prediction"] for t in traces])
                                step_entropy = None
                                if args.stop_signal == "consensus+entropy":
                                    # Step-level criterion: the reasoning itself must have
                                    # stabilised, not just the answers agreeing.
                                    entropies = [e for t in traces
                                                 for e in (t.get("step_entropies") or [])]
                                    step_entropy = (sum(entropies) / len(entropies)) if entropies else None
                                    stable = step_entropy is not None and step_entropy <= args.entropy_max
                                    if top is not None and share >= args.tau and stable:
                                        stopped_early = True
                                        stopped_on = {"share": share, "step_entropy": step_entropy}
                                        break
                                elif top is not None and share >= args.tau:
                                    stopped_early = True
                                    stopped_on = {"share": share, "step_entropy": step_entropy}
                                    break
                    except ServerDied:
                        raise                # see the note at the first call site
                    except Exception as exc:
                        print(f"  {row.get('id')} ERROR {exc}", flush=True)
                        continue
                    if not traces:
                        continue
                    top, share = grading.majority_answer([t["prediction"] for t in traces])
                    chosen = dict(traces[0])
                    # For alloc-only the probe already IS the trace, so it must not be added
                    # a second time: that would double-count its tokens.
                    charged = [] if (alloc_only and probe in traces) else [probe]
                    chosen.update({
                        "phase": "adaptive_choice", "consensus_answer": top,
                        "consensus_share": share, "traces": len(traces),
                        "stopped_early": stopped_early, "ablation": args.ablate,
                        "stop_signal": args.stop_signal, "stopped_on": stopped_on,
                        "reused_probe": reused_probe,
                        "probe_reasoning_tokens": probe["reasoning_tokens"],
                        "allocated_budget": budget,
                        "prediction": top,
                        "correct": grading.grade(top, chosen["gold"],
                                                 DATASETS[args.dataset]["grade_as"]),
                        # Charge the probe too, so the cost comparison is honest.
                        "completion_tokens": sum(t["completion_tokens"] for t in traces + charged),
                        "reasoning_tokens": sum(t["reasoning_tokens"] for t in traces + charged),
                        "content_tokens": sum(t["content_tokens"] for t in traces + charged),
                        "seconds": sum(t["seconds"] for t in traces + charged),
                    })
                    records.append(chosen)
                    write_record(folder, chosen)
                    print(f"  [{position}/{len(groups[budget])}] {str(row.get('id'))[:20]:<20} "
                          f"traces={len(traces)}{'*' if stopped_early else ' '} "
                          f"tok={chosen['completion_tokens']:<6} ok={chosen['correct']}", flush=True)
            finally:
                stop_quietly(server)
                time.sleep(6)

    elif args.mode == "selfbudget":
        # The model states its own thinking budget before solving, and that budget is then
        # APPLIED. This is the prompt-only version of SelfBudgeter (arXiv:2505.11274, Findings of
        # ACL 2026), which is the closest prior work: they use this exact output format, with
        # <budget></budget> before the solution, on DeepSeek-R1-Distill-Qwen-1.5B. Their version
        # is fine-tuned (cold-start SFT then GRPO); this one is NOT trained at all, which is the
        # point of running it - it measures what the prompt alone is worth.
        #
        # Two phases, for the same reason `adaptive` has two: the thinking budget is a
        # server-level flag in llama.cpp, so each distinct budget costs a server launch and the
        # prediction must be collected before it can be applied.
        #
        # Phase 1 additionally records whether the model's prediction was PARSEABLE. That rate is
        # a first-class result, not a diagnostic: a method whose budget cannot be extracted from
        # its own output is not applicable, and reporting accuracy for the subset that parsed
        # while hiding the rest would be the same "plausible aggregate disagreeing with its own
        # records" failure this project keeps meeting.
        print(f"##### phase 1: self-estimation at budget={args.estimate_budget} #####", flush=True)
        # Which prompt, and where it goes. Both are recorded in the metadata, so a result can
        # never be attributed to the wrong wording.
        if args.budget_prompt_variant == "verbatim":
            prompt_text = SELFBUDGET_VERBATIM_TEMPLATE
        elif args.budget_prompt_variant == "instructed":
            prompt_text = SELFBUDGET_INSTRUCTED_TEMPLATE
        else:
            prompt_text = SELFBUDGET_MINIMAL_TEMPLATE
        as_system = args.budget_prompt_placement == "system"
        print(f"  prompt variant={args.budget_prompt_variant} "
              f"placement={'system role' if as_system else 'prepended to the question'}",
              flush=True)
        if not as_system:
            # Prepend: their Figure 3 ends with "Question: ", i.e. the template is part of the
            # user turn. Only applied in phase 1 - the applied phase must ask the ORDINARY question,
            # otherwise accuracy is measured on a prompt that invites a preamble it no longer needs.
            rows = [dict(r, question=prompt_text + question_of(r)) for r in rows]

        if args.budget_fewshot_k > 0:
            # Exemplars come from questions the arm itself is NOT scored on, and their budget
            # values are MEASURED from this model's own unconstrained lengths where a greedy run
            # exists. An invented value would make a positive result unattributable - the model
            # might be anchoring on the number rather than estimating its own.
            exemplars = fewshot_exemplars(args.model, args.dataset, rows, args.budget_fewshot_k)
            if len(exemplars) < args.budget_fewshot_k:
                print(f"  WARNING: only {len(exemplars)} measured exemplars available for "
                      f"k={args.budget_fewshot_k}; the rest would need invented budgets, which "
                      f"would make a positive result unattributable. Proceeding with "
                      f"{len(exemplars)} and recording the shortfall.", flush=True)
            print(f"  few-shot exemplars: {len(exemplars)} "
                  f"(budgets: {[e['placeholder_budget'] for e in exemplars]})", flush=True)
            if exemplars:
                rows = [dict(r, question=build_fewshot_budget_prompt(
                    question_of(r), exemplars, len(exemplars))) for r in rows]
                args.fewshot_used = len(exemplars)
            else:
                args.fewshot_used = 0

        predictions = {}
        server = make_server(spec, args.estimate_budget, args.ctx)
        server.start()
        try:
            for position, row in enumerate(rows, 1):
                try:
                    record = generate_checked(
                        server, row, args.dataset, args,
                        args.estimate_budget,
                        system_prompt=prompt_text if as_system else None)
                except ServerDied:
                    raise
                except Exception as exc:
                    print(f"  estimate {row.get('id')} ERROR {exc}", flush=True)
                    continue
                predicted, how = grading.parse_budget_prediction(
                    (record.get("content") or "") + "\n" + (record.get("reasoning") or ""))
                record["phase"] = "self_estimate"
                record["budget_prompt_variant"] = args.budget_prompt_variant
                record["budget_prompt_placement"] = args.budget_prompt_placement
                record["predicted_budget"] = predicted
                record["predicted_budget_how"] = how
                write_record(folder, record)
                predictions[str(row.get("id"))] = record
                # First phase, so the ANSWER here is incidental: correctness at the estimation
                # budget is not the arm's result and must not be read as one. What matters is
                # whether the model produced a usable number.
                shown = f"{predicted}" if predicted else f"UNPARSED ({how})"
                print(f"  estimate [{position}/{len(rows)}] {str(row.get('id'))[:20]:<20} "
                      f"predicted={shown:<22} tok={record['completion_tokens']}", flush=True)
        finally:
            stop_quietly(server)
            time.sleep(6)

        parsed = sum(1 for r in predictions.values() if r.get("predicted_budget"))
        print(f"\n  self-estimation parse rate: {parsed}/{len(predictions)}"
              f" = {parsed / max(len(predictions), 1):.1%}", flush=True)

        # Phase 2: group by PREDICTED budget and run each group with one server. Budgets are
        # snapped to a grid so that near-identical predictions do not each cost a server launch,
        # and the snap direction is recorded: rounding down saves compute and risks truncation,
        # rounding up costs compute and is safe. We round UP, because a method that truncates its
        # own predicted-sufficient reasoning is not the method under test.
        # The snap grid must contain a value at or below the smallest prediction, or a small
        # prediction is silently promoted and never applied. Measured failure this fixes: the model
        # predicted 100, the default grid starts at 512, and every applicable question therefore ran
        # at 512 - so the budget under test was never tested. See models.adaptive_snap_grid.
        grid = model_registry.adaptive_snap_grid(
            [r["predicted_budget"] for r in predictions.values() if r.get("predicted_budget")])
        print(f"  snap grid={grid}", flush=True)
        groups = collections.defaultdict(list)
        for row in rows:
            record = predictions.get(str(row.get("id")))
            if record is None or not record.get("predicted_budget"):
                continue
            predicted = record["predicted_budget"]
            applied = min([gb for gb in grid if gb >= predicted] or [max(grid)])
            record["applied_budget"] = applied
            groups[applied].append(row)
            write_record(folder, record)

        print(f"\n##### phase 2: applying self-predicted budgets -> "
              f"{ {b: len(g) for b, g in sorted(groups.items())} } #####", flush=True)

        for budget in sorted(groups):
            print(f"\n--- applied budget={budget}  questions={len(groups[budget])} ---", flush=True)
            server = make_server(spec, budget, args.ctx)
            server.start()
            try:
                for position, row in enumerate(groups[budget], 1):
                    estimate = predictions[str(row.get("id"))]
                    try:
                        record = generate_checked(server, row, args.dataset, args, budget)
                    except ServerDied:
                        raise
                    except Exception as exc:
                        print(f"  {row.get('id')} ERROR {exc}", flush=True)
                        continue
                    record["phase"] = "applied"
                    record["predicted_budget"] = estimate.get("predicted_budget")
                    record["applied_budget"] = budget
                    # Charge the estimation generation to the question: the prediction is not
                    # free, and an arm that reports only the applied trace's tokens would
                    # understate its own cost by the whole estimation phase.
                    record["estimate_completion_tokens"] = estimate.get("completion_tokens") or 0
                    record["completion_tokens"] = (
                        (record.get("completion_tokens") or 0)
                        + (estimate.get("completion_tokens") or 0))
                    record["reasoning_tokens"] = (
                        (record.get("reasoning_tokens") or 0)
                        + (estimate.get("reasoning_tokens") or 0))
                    record["content_tokens"] = (
                        (record.get("content_tokens") or 0)
                        + (estimate.get("content_tokens") or 0))
                    records.append(record)
                    write_record(folder, record)
                    print(f"  [{position}/{len(groups[budget])}] {str(row.get('id'))[:20]:<20} "
                          f"predicted={record['predicted_budget']:<7} applied={budget:<6} "
                          f"tok={record['completion_tokens']:<6} ok={record['correct']}",
                          flush=True)
            finally:
                stop_quietly(server)
                time.sleep(6)

    elif args.mode == "sysbudget":
        # The model is TOLD a reasoning budget in a system message and is NOT capped. This is
        # BudgetThinker's marker (arXiv:2508.17196) without their fine-tuning, so it measures how
        # much of their result the marker alone can produce.
        #
        # ONE SERVER for the whole arm, at budget -1. That is the structural difference from every
        # other mode here: the thing under test is a PROMPT, not a server flag, so varying the
        # requested budget does not cost a server launch. It also means any compliance we measure
        # cannot be the server enforcing the number - if the model obeys, it obeyed a sentence.
        #
        # Args: --budgets is the list of REQUESTED token budgets (0 = the no-budget control, which
        # carries identical wording minus the budget clause).
        requested = [int(b) for b in args.budgets.split(",")]
        print(f"##### sysbudget: requested budgets {requested} (0 = control) #####", flush=True)
        print("  server budget is UNBUDGETED (-1); compliance is measured, not enforced", flush=True)
        server = make_server(spec, -1, args.ctx)
        try:
            server.start()
        except RemoteSetupError:
            raise
        except Exception as exc:
            raise ServerDied(f"server failed to start for sysbudget: {exc}")
        try:
            for req in sorted(requested):
                label = "control" if req <= 0 else str(req)
                print(f"##### requested={label} #####", flush=True)
                for position, row in enumerate(rows, 1):
                    if (req, str(row.get("id"))) in skipped:
                        continue
                    question = question_of(row)
                    if req <= 0:
                        system_text = SYSBUDGET_CONTROL_TEMPLATE.format(question=question)
                    else:
                        system_text = SYSBUDGET_TEMPLATE.format(budget=req, question=question)
                    try:
                        result = generate_checked(server, row, args.dataset, args, budget=-1,
                                                  system_prompt=system_text)
                    except ServerDied:
                        # MUST come before `except Exception`: ServerDied is a RuntimeError, so a
                        # broad handler swallows it and the arm "completes" with a summary built
                        # from runner failures.
                        raise
                    except Exception as exc:
                        print(f"  [{position}/{len(rows)}] {row.get('id')} ERROR {exc}",
                              flush=True)
                        continue
                    # run_generation already sets prediction, correct and level, so this only adds
                    # the sysbudget-specific fields. Re-deriving them here would create a second
                    # grading path that could disagree with the one every other mode uses.
                    record = result.to_dict() if hasattr(result, "to_dict") else dict(result)
                    record["budget"] = -1          # truthful: the server had no cap
                    record["requested_budget"] = req
                    record["sysbudget_prompt"] = system_text
                    record["phase"] = "sysbudget"
                    # The measurement: did the model stop where it was asked to stop?
                    rea = record.get("reasoning_tokens") or 0
                    record["over_requested"] = (req > 0 and rea > req)
                    record["adherence_ratio"] = (rea / req) if req > 0 else None
                    records.append(record)
                    write_record(folder, record)
                    flag = ""
                    if req > 0:
                        flag = f" req={req:<5} ratio={rea / req:>5.2f}" + (
                            "  OVER" if rea > req else "")
                    print(f"  [{position}/{len(rows)}] {str(row.get('id'))[:20]:<20} "
                          f"reason={rea:<6} tok={record['completion_tokens']:<6} "
                          f"ok={record['correct']}{flag}", flush=True)
        finally:
            stop_quietly(server)
            time.sleep(6)

    summary = {
        "config": {"mode": args.mode, "model": args.model, "dataset": args.dataset,
                   "questions": len(rows), "samples": args.samples,
                   "ablate": args.ablate, "probe_budget": args.probe_budget},
        "elapsed_seconds": round(time.time() - started, 1),
        "overall": summarize(records),
    }
    # For the alloc-only ablation, report how often the probe was actually reused. Zero reuse
    # means the probe budget sat above every allocation, so no rollout was ever reused and the
    # arm is really a fixed-budget run - which is a silent failure of the ablation.
    if args.mode == "adaptive" and args.ablate == "alloc-only":
        reuse = [bool(r.get("reused_probe")) for r in records]
        summary["probe_reuse"] = {
            "count": sum(reuse), "of": len(reuse),
            "rate": (sum(reuse) / len(reuse)) if reuse else 0.0,
            "note": ("Zero reuse means the probe budget exceeded every allocated budget; the "
                     "arm then measures a fixed budget rather than allocation. Lower "
                     "--probe-budget to at most the smallest budget in the grid.")
        }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"\n=== {args.mode} on {args.dataset} ({args.model}) ===")
    overall = summary["overall"]
    if overall.get("n"):
        print(f"  n={overall['n']}  accuracy={overall['accuracy']:.1%}  "
              f"mean_traces={overall['mean_traces']:.1f}")
        print(f"  tokens/question={overall['mean_completion_tokens']:.0f}  "
              f"tokens/trace={overall['mean_tokens_per_trace']:.0f}  "
              f"(reasoning={overall['mean_reasoning_tokens']:.0f}, answer={overall['mean_content_tokens']:.0f})")
        print(f"  answered={overall['answered_rate']:.0%}  length_finish={overall['length_finish_rate']:.0%}  "
              f"answer_cap={overall['answer_cap_rate']:.0%}  errors={overall['errors']}")
        if overall.get("early_stop_rate") is not None:
            print(f"  early_stop_rate={overall['early_stop_rate']:.0%}")
        for level, stats in (overall.get("by_level") or {}).items():
            print(f"    L{level}: n={stats['n']} acc={stats['accuracy']:.0%} "
                  f"tokens={stats['mean_completion_tokens']:.0f}")
    print(f"\nwrote {folder}")


if __name__ == "__main__":
    try:
        main()
    except RemoteSetupError as exc:
        # Exit 4, distinct from the 3 that means "transient, retry me". The wrapper treats
        # anything but 3 as permanent, which is exactly right here.
        print(f"\n!!! REMOTE HOST NOT SET UP: {exc}", flush=True)
        print("    Not transient -- retrying would repeat the same failure. Fix the host, "
              "then re-run; --resume makes that free.", flush=True)
        raise SystemExit(4)
    except ServerDied as exc:
        # Deliberately no summary.json. An arm whose server died mid-flight has no valid
        # aggregate, and summary.json is exactly what the analysis stages read -- leaving it
        # absent makes the run unmistakably incomplete, while the partial generations.jsonl
        # stays behind as evidence of where it stopped.
        print(f"\n!!! ARM ABORTED: {exc}", flush=True)
        print("    No summary.json was written: records after the crash are runner failures, "
              "not model results. Re-run this arm.", flush=True)
        raise SystemExit(3)
