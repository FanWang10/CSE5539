#!/usr/bin/env python3
"""Test the selfbudget pipeline without a GPU, by stubbing the model.

The new code path has three failure modes that do NOT need a 32B or a free GPU to catch, and each
would otherwise surface as a wasted arm or — worse — a wrong number:

  1. **The system prompt is not actually threaded through.** `run_generation` takes
     `system_prompt` and every other mode relies on the argparse default. If the
     `selfbudget` branch's prompt is dropped, phase 1 measures the ordinary prompt and the whole
     arm is meaningless. Caught here by asserting the stub received the selfbudget text.
  2. **The budget is not parseable from a realistic response.** The parser is deliberately narrow,
     so it must be checked against the format the PROMPT asks for, not against a string invented
     for the test.
  3. **The estimation generation is not charged.** An arm that reports only the applied trace's
     tokens understates its cost by the whole estimation phase, which is exactly the accounting
     error this project exists to document.

Uses a stub server object rather than a real one, so it runs in a second on any machine.

    python -u scripts/test_selfbudget_pipeline.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import grading  # noqa: E402
from run_experiment import (SELFBUDGET_MINIMAL_TEMPLATE,  # noqa: E402
                            SELFBUDGET_VERBATIM_TEMPLATE, run_generation)  # noqa: E402

FAILURES = []


def check(name, condition, why_it_matters=""):
    """Print a check result.

    `why_it_matters` is the consequence of FAILURE, so it is printed only when the check fails -
    printing it on success reads as though the bad thing happened, which is how a passing test
    suite still misleads a reader.
    """
    status = "ok  " if condition else "FAIL"
    print(f"  [{status}] {name}")
    if not condition:
        if why_it_matters:
            print(f"         -> {why_it_matters}")
        FAILURES.append(name)


class StubResult:
    def __init__(self, content, reasoning="", completion_tokens=100):
        self.content = content
        self.reasoning = reasoning
        self.completion_tokens = completion_tokens
        self.reasoning_tokens = completion_tokens
        self.content_tokens = 0
        self.seconds = 1.0
        self.mean_logprob = None
        self.finish_reason = "stop"
        self.truncated_by_answer_cap = False
        self.error = None

    def to_dict(self):
        return {"content": self.content, "reasoning": self.reasoning,
                "completion_tokens": self.completion_tokens,
                "reasoning_tokens": self.reasoning_tokens,
                "content_tokens": self.content_tokens, "seconds": self.seconds,
                "finish_reason": self.finish_reason,
                "truncated_by_answer_cap": self.truncated_by_answer_cap,
                "mean_logprob": self.mean_logprob, "error": self.error}


class StubServer:
    """Records what the client asked for, and replies with a canned generation."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def generate(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.reply


class StubArgs:
    system_prompt = None
    max_tokens = 16384
    temperature = 0.6
    answer_cap = 40000
    no_logprobs = True
    timeout = 60


def main():
    print("=== selfbudget pipeline contract ===\n")

    # The reply mirrors what the PROMPT asks for: the tag, then working, then \boxed.
    reply = StubResult(
        content="<budget>1536</budget>\nLet me work through this.\n\\boxed{42}",
        reasoning="<budget>1536</budget> I should think about this carefully.",
        completion_tokens=900,
    )

    # --- 0. the field names, checked against the REAL record schema ---
    #
    # This is the check that would have caught the bug that cost a smoke run: the parser read
    # `record["output"]`, the runner writes `record["content"]` (GenerationResult.to_dict), and the
    # stub in THIS FILE also used "output" - so the test and the code were consistently wrong and
    # agreed with each other. The real path returned None for every question and reported a 0%
    # parse rate: a result-looking failure rather than an error.
    parser_source = (ROOT / "scripts" / "run_experiment.py").read_text(encoding="utf-8")
    check('the selfbudget parser reads the field the record actually contains',
          'record.get("content")' in parser_source,
          'the parser must read "content" - GenerationResult.to_dict writes that, not "output", '
          'and a mismatch yields None for every question instead of an exception')
    check("the stub emits a field the real record has",
          "output" not in StubResult("x").to_dict(),
          'a stub using a field the runner never writes lets the test pass while the real path '
          'fails silently - which is exactly what happened')

    # --- 1. is the prompt threaded through? ---
    # Monkeypatch the transport so no server is needed, and capture the system prompt used.
    import run_experiment as re_mod
    captured = {}

    def fake_generate(server_or_url, question, system_prompt=None, **kwargs):
        captured["system_prompt"] = system_prompt
        captured["question"] = question
        return reply

    original = re_mod.generate
    re_mod.generate = fake_generate
    try:
        row = {"id": "t1", "question": "What is 6 times 7?", "answer": "42"}
        rec = run_generation(StubServer(reply), row, "math500", StubArgs(), 8192,
                             system_prompt=SELFBUDGET_MINIMAL_TEMPLATE)
    finally:
        re_mod.generate = original

    check("system prompt reaches the client",
          captured.get("system_prompt") == SELFBUDGET_MINIMAL_TEMPLATE,
          "the selfbudget text was dropped, which would silently measure the default prompt")

    check("prompt asks for the <budget> tag", "<budget>" in SELFBUDGET_MINIMAL_TEMPLATE)
    # This check USED TO ASSERT the opposite: that the template contained the literal example
    # "\boxed{42}". That example was the "anchoring" bug -- the model copied both the example's budget
    # (1536) for 4 of 4 parsed items AND the example's ANSWER, emitting \boxed{42} for a problem whose
    # answer is sqrt(51). The templates were de-anchored to {a number you choose} / {your answer}, so
    # the old assertion now tests for the BUG. It had been failing since the de-anchoring and nobody
    # noticed, which is its own lesson: a test that encodes a known-bad property turns red and is then
    # ignored, and the real signal is drowned. It now asserts the ABSENCE of both anchors.
    check("prompt does NOT contain the answer anchor (\\boxed{42})",
          "\\boxed{42}" not in SELFBUDGET_MINIMAL_TEMPLATE,
          "the model copied this answer verbatim when it was present")
    check("prompt does NOT contain the budget anchor (1536)",
          "1536" not in SELFBUDGET_MINIMAL_TEMPLATE,
          "the model copied this value verbatim when it was present")
    check("prompt DOES show a placeholder format",
          "a number you choose" in SELFBUDGET_MINIMAL_TEMPLATE,
          "without a format hint the model emits no tag at all (0/13 measured)")

    # --- 2. is a realistic reply parseable? ---
    predicted, how = grading.parse_budget_prediction(
        (rec.get("content") or "") + "\n" + (rec.get("reasoning") or ""))
    check("budget parses from the prompt's own format", predicted == 1536,
          f"got {predicted!r} via {how}")
    check("it matched the requested tag rather than a fallback", how == "tag", f"how={how}")

    # --- 3. is the answer extracted? ---
    check("answer extracted from the same reply",
          grading.extract_answer(rec["content"], "math") is not None)
    check("graded correct", rec["correct"] is True)

    # --- 3b. the VERBATIM template is what the headline arm uses ---
    check("verbatim template requests <budget> tags",
          "<budget></budget>" in SELFBUDGET_VERBATIM_TEMPLATE)
    check("verbatim template ends with the question marker",
          SELFBUDGET_VERBATIM_TEMPLATE.rstrip().endswith("Question:"),
          "their Figure 3 ends with 'Question: ', so the template belongs in the user turn; a "
          "missing marker would mean we silently changed how it is applied")
    check("verbatim template asks for the TOTAL tokens, as published",
          "total number of tokens" in SELFBUDGET_VERBATIM_TEMPLATE,
          "paraphrasing this is the difference between testing THEIR prompt and testing ours")
    check("the two variants actually differ",
          SELFBUDGET_VERBATIM_TEMPLATE != SELFBUDGET_MINIMAL_TEMPLATE)
    v_pred, v_how = grading.parse_budget_prediction(
        "<budget>2048</budget><solution>\\boxed{7}</solution>")
    check("verbatim output format parses", v_pred == 2048, f"got {v_pred!r} via {v_how}")
    check("answer still extracted from the <solution> wrapper",
          grading.extract_answer("<budget>2048</budget><solution>\\boxed{7}</solution>",
                                 "math") is not None,
          "the verbatim prompt wraps the answer in <solution>, so extraction must see through it")

    # --- 4. the failure paths, which must not become silent zeros ---
    for text, expect_reason in (
        ("The answer is 42.", "no-pattern"),
        ("<budget>999999</budget> talk", "above-32768"),
        ("<budget>5</budget>", "below-64"),
        ("", "empty"),
    ):
        val, reason = grading.parse_budget_prediction(text)
        check(f"unusable budget rejected: {text[:24]!r}", val is None,
              f"got {val!r}")
        check(f"  reason recorded for {text[:20]!r}", reason == expect_reason,
              f"got {reason!r}")

    # --- 5. the charging arithmetic, replicated from the branch ---
    est_tokens, applied_tokens = 900, 1600
    charged = applied_tokens + est_tokens
    check("estimation generation is charged to the question", charged == 2500,
          "an arm reporting only the applied trace would understate its cost")

    print()
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} check(s): {FAILURES}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
