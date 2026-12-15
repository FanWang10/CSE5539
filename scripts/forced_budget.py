#!/usr/bin/env python3
"""Client-side thinking budgets: a hard cap, or a forced length (s1-style budget forcing).

The server-side budget (llama.cpp ``--reasoning-budget``, vLLM ``thinking_token_budget``) is only a
ceiling. A model that stops thinking below it is unaffected, so budgets above the model's natural
length measure the same thing twice, and the answer channel is left unbounded. This module runs the
budget on the client instead, through the plain text-completion endpoint, so both engines behave the
same way:

``cap``    think until ``</think>`` or until B thinking tokens, whichever comes first.
``force``  as ``cap``, but if the model tries to close its thinking before B tokens, drop the
           ``</think>``, append "Wait" and let it continue (Muennighoff et al., 2025). Thinking
           therefore ends at B unless the model refuses to continue ``max_waits`` times in a row.

In both modes the thinking is then closed with ``</think>`` and the answer is generated under its own
token cap (``answer_tokens``), so a short thinking budget cannot be bypassed by reasoning in the answer.

Token counts come from the server's ``usage`` field for each call, plus the tokenized length of every
inserted "Wait", so ``reasoning_tokens`` and ``content_tokens`` are exact rather than estimated.
Re-tokenizing the concatenated text at each continuation can differ from the model's own
tokenization by a token or so at the seams; that is the price of working through a text API.
"""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass

from reasoning_client import ExternalServer, Generation, LlamaServer

THINK_OPEN = "<think>"
THINK_CLOSE = "</think>"


@dataclass
class ForcedGeneration(Generation):
    budget_mode: str = "cap"
    thinking_budget: int | None = None
    exact_reasoning_tokens: int = 0
    exact_content_tokens: int = 0
    waits: int = 0
    think_end: str | None = None      # "natural", "budget", "wait_limit"
    answer_truncated: bool = False
    backoff_tokens: int = 0           # cut_at="boundary": thinking tokens dropped to reach a break
    exit_text: str | None = None      # wrap-up text inserted before </think>, if any

    @property
    def reasoning_tokens(self) -> int:
        return self.exact_reasoning_tokens

    @property
    def content_tokens(self) -> int:
        return self.exact_content_tokens

    def to_dict(self) -> dict:
        out = super().to_dict()
        out.update({
            "budget_mode": self.budget_mode,
            "thinking_budget": self.thinking_budget,
            "waits": self.waits,
            "think_end": self.think_end,
            "hit_budget": self.think_end == "budget",
            "answer_truncated": self.answer_truncated,
            "backoff_tokens": self.backoff_tokens,
            "exit_text": self.exit_text,
            # The check the lambda correction needs: an empty answer makes lambda ~ 0 and every
            # relocation test look perfect. Recorded per trace so it can be reported next to lambda.
            "empty_answer": not self.content.strip(),
        })
        return out


def _post(url: str, payload: dict, timeout: int) -> dict:
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


class _Engine:
    """The few endpoints this module needs, for llama-server and for vLLM."""

    def __init__(self, server, timeout: int):
        self.base = server.base_url.rstrip("/")
        self.alias = server.alias
        self.is_vllm = isinstance(server, ExternalServer)
        self.timeout = timeout

    def prompt_for(self, messages: list) -> str:
        if self.is_vllm:
            tokens = _post(self.base + "/tokenize",
                           {"model": self.alias, "messages": messages,
                            "add_generation_prompt": True}, self.timeout)["tokens"]
            return _post(self.base + "/detokenize",
                         {"model": self.alias, "tokens": tokens}, self.timeout)["prompt"]
        return _post(self.base + "/apply-template", {"messages": messages}, self.timeout)["prompt"]

    def count(self, text: str) -> int:
        if self.is_vllm:
            body = {"model": self.alias, "prompt": text, "add_special_tokens": False}
        else:
            body = {"content": text, "add_special": False}
        return len(_post(self.base + "/tokenize", body, self.timeout)["tokens"])

    def complete(self, prompt: str, max_tokens: int, temperature: float, stop=None,
                 seed: int | None = None) -> tuple[str, int, int, str]:
        payload = {"model": self.alias, "prompt": prompt, "max_tokens": max_tokens,
                   "temperature": temperature, "stream": False}
        if stop:
            payload["stop"] = stop
        if seed is not None:
            payload["seed"] = seed
        body = _post(self.base + "/v1/completions", payload, self.timeout)
        choice = body["choices"][0]
        usage = body.get("usage") or {}
        return (choice.get("text") or "", int(usage.get("completion_tokens") or 0),
                int(usage.get("prompt_tokens") or 0), choice.get("finish_reason") or "stop")


def open_thinking(prompt: str) -> str:
    """Make sure the prompt ends inside an open think block.

    R1-Distill templates already end with ``<think>\\n``; Qwen3 templates end with the assistant
    header and leave ``<think>`` to the model.
    """
    if prompt.rstrip().endswith(THINK_OPEN):
        return prompt if prompt.endswith("\n") else prompt + "\n"
    return prompt + THINK_OPEN + "\n"


def generate_budgeted(server, question: str, budget: int | None, mode: str = "cap",
                      system_prompt: str | None = None, temperature: float = 0.6,
                      answer_tokens: int = 2048, max_think_tokens: int = 32768,
                      wait_text: str = "\nWait", max_waits: int = 32, min_room: int = 8,
                      timeout: int = 1800, seed: int | None = None,
                      cut_at: str = "hard", max_backoff: int = 128,
                      exit_text: str = "") -> ForcedGeneration:
    """One generation under a client-side thinking budget.

    ``budget`` None or negative means unbudgeted: think until the model stops, up to
    ``max_think_tokens``. ``mode`` is "cap" or "force"; "force" without a budget is an error.
    ``min_room``: stop forcing when fewer than this many budget tokens are left, since a
    continuation that short only adds a "Wait" and nothing else.
    ``cut_at``: "hard" closes the thinking exactly at the budget; "boundary" backs off to the last
    paragraph break when it is within ``max_backoff`` tokens (``backoff_tokens`` records how far).
    ``exit_text``: text written inside the think block just before ``</think>`` when the budget
    ended the thinking, e.g. a wrap-up instruction. It is not counted as thinking.
    """
    if mode not in ("cap", "force"):
        raise ValueError(f"mode must be 'cap' or 'force', not {mode!r}")
    if cut_at not in ("hard", "boundary"):
        raise ValueError(f"cut_at must be 'hard' or 'boundary', not {cut_at!r}")
    unbudgeted = budget is None or budget < 0
    if mode == "force" and unbudgeted:
        raise ValueError("force mode needs a positive budget")
    limit = max_think_tokens if unbudgeted else int(budget)

    result = ForcedGeneration(budget_mode=mode, thinking_budget=None if unbudgeted else limit)
    engine = _Engine(server, timeout)
    start = time.perf_counter()
    try:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": question})
        prefix = open_thinking(engine.prompt_for(messages))

        thinking, used, wait_cost = "", 0, None
        while True:
            text, n, prompt_n, finish = engine.complete(
                prefix + thinking, max_tokens=max(1, limit - used),
                temperature=temperature, stop=[THINK_CLOSE], seed=seed)
            if not result.prompt_tokens:
                result.prompt_tokens = prompt_n
                result.ttft_seconds = round(time.perf_counter() - start, 3)
            # Some servers leave the stop string in the text; it must not be counted as thinking.
            if THINK_CLOSE in text:
                text = text.split(THINK_CLOSE, 1)[0]
                finish = "stop"
            thinking += text
            used += n
            if finish == "length" or used >= limit:
                result.think_end = "budget" if not unbudgeted else "max_think_tokens"
                break
            # The model closed its thinking (or emitted EOS) before the budget.
            if mode == "force" and limit - used >= min_room:
                if result.waits >= max_waits:
                    result.think_end = "wait_limit"
                    break
                if wait_cost is None:
                    wait_cost = engine.count(wait_text)
                thinking += wait_text
                used += wait_cost
                result.waits += 1
                continue
            result.think_end = "natural"
            break

        # Interventions on a budget cut (H4, H5). Both act only when the budget ended the thinking;
        # a trace that closed naturally is left exactly as the model wrote it.
        cut = result.think_end in ("budget", "max_think_tokens")
        if cut and cut_at == "boundary":
            # Back off to the last paragraph break, so the model is not stopped mid-step. Bounded:
            # if the last break is further back than max_backoff tokens, keep the hard cut rather
            # than throw away a large share of the budget and confound the comparison.
            at = thinking.rstrip().rfind("\n\n")
            if at > 0:
                dropped = engine.count(thinking[at:])
                if dropped <= max(max_backoff, 0):
                    thinking = thinking[:at]
                    used -= dropped
                    result.backoff_tokens = dropped
        if cut and exit_text:
            result.exit_text = exit_text

        result.reasoning = thinking
        result.exact_reasoning_tokens = used

        closing = exit_text if cut and exit_text else ""
        closing += ("" if (thinking + closing).endswith("\n") else "\n") + THINK_CLOSE + "\n\n"
        answer, n, _, finish = engine.complete(prefix + thinking + closing,
                                               max_tokens=answer_tokens,
                                               temperature=temperature, seed=seed)
        result.content = answer
        result.exact_content_tokens = n
        result.answer_truncated = finish == "length"
        result.finish_reason = finish
    except Exception as exc:  # recorded, as generate() does, so the runner's error guards apply
        result.error = f"{type(exc).__name__}: {exc}"

    result.completion_tokens = result.exact_reasoning_tokens + result.exact_content_tokens
    result.seconds = round(time.perf_counter() - start, 2)
    return result
