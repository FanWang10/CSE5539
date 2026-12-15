#!/usr/bin/env python3
"""Model registry: the proposal's subjects mapped to measured serving configs.

Every entry was measured by `scripts/fit_models.py`; `vram_mb` is the observed peak
GPU dedicated memory and `tok_per_s` the observed decode rate. Context sizes are
chosen to keep each model inside the 10 GB working cap with room for a long thinking
trace, since a reasoning model that cannot finish a thought is not usable here.

Keep this file in sync with results/model_fit.json when models are added.
"""

from __future__ import annotations

from pathlib import Path

MODELS_DIR = Path.home() / ".lmstudio/models"

# role: primary | second-family | small
REGISTRY = {
    "r1-distill-7b": {
        "gguf": "unsloth/deepseek-r1-distill-qwen-7b-gguf/DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
        "family": "DeepSeek-R1-Distill-Qwen",
        "params": "7B",
        "role": "primary",
        # ctx must stay at 16k with an f16 KV cache. A quantized KV cache is NOT safe for
        # this model: q4_0 produced token salad ('222222222222<think> Okay, so so...') and
        # non-terminating runs, and q8_0 failed to load on this build. Measured with f16:
        # 8k=9,463  12k=9,707  16k=9,947  20k=10,183  32k=10,903 (over the cap).
        "ctx": 16384,
        "kv": "f16",
        "vram_mb": 9947,
        "tok_per_s": 67.4,
        "port": 1250,
    },
    "r1-distill-7b-q6k": {
        # Higher-precision twin of r1-distill-7b, added to separate quantization loss from
        # everything else. Our Q4_K_M measures 80.4% on MATH500 against a published 92.8%
        # while matching on AIME, so the gap is not a general pipeline fault. Running the same
        # arm at Q6_K isolates how much of it is the weights; the other candidate is
        # single-trace versus 64-sample averaging.
        #
        # 5.82 GB of weights still leaves room for an f16 KV cache at 16k under the 10 GB cap.
        # Q8_0 (8.10 GB) would fit the weights but not the cache, so Q6_K is the highest
        # precision that stays under the limit.
        "gguf": "unsloth/deepseek-r1-distill-qwen-7b-gguf/DeepSeek-R1-Distill-Qwen-7B-Q6_K.gguf",
        "family": "DeepSeek-R1-Distill-Qwen",
        "params": "7B",
        "role": "primary",
        "ctx": 16384,
        "kv": "f16",
        "vram_mb": None,
        "tok_per_s": None,
        "port": 1250,
        "verified": False,
        "note": "measure with scripts/fit_models.py before trusting VRAM or speed",
    },
    "r1-distill-1.5b": {
        "gguf": "unsloth/deepseek-r1-distill-qwen-1.5b-gguf/DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf",
        "family": "DeepSeek-R1-Distill-Qwen",
        "params": "1.5B",
        "role": "small",
        "ctx": 32768,
        "kv": "f16",
        "vram_mb": 6189,
        "tok_per_s": 213.0,
        "port": 1251,
    },
    "qwen3-4b": {
        "gguf": "qwen/qwen3-4b-gguf/Qwen3-4B-Q4_K_M.gguf",
        "family": "Qwen3",
        "params": "4B",
        "role": "second-family",
        "ctx": 16384,
        "kv": "f16",
        "vram_mb": 9046,
        "tok_per_s": 101.7,
        "port": 1252,
    },
    "qwen3-8b": {
        "gguf": "lmstudio-community/Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf",
        "family": "Qwen3",
        "params": "8B",
        "role": "second-family",
        # At 12k with f16 KV this measured 10,569 MB, over the cap; 8k keeps it inside.
        "ctx": 8192,
        "kv": "f16",
        "vram_mb": 10150,
        "tok_per_s": 63.2,
        "port": 1253,
    },
    # Retained from the earlier session as a spare 8B subject.
    # NOTE: measured with q4_0 KV originally; q4_0 is unsafe for this model family, so the
    # config below is the f16 estimate and has NOT been re-measured. Treat as unverified.
    "r1-0528-qwen3-8b": {
        "gguf": "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf",
        "family": "DeepSeek-R1-0528-Qwen3",
        "params": "8B",
        "role": "spare",
        "ctx": 8192,
        "kv": "f16",
        "vram_mb": None,
        "tok_per_s": None,
        "verified": False,
        "port": 1254,
    },
    # --- Models the local 12 GB card excluded ------------------------------------------
    # HARDWARE_MODEL_ASSESSMENT.md 3 rejected QwQ-32B after measuring 12,271 MB of GPU
    # memory with only 1.1-1.7 GB of system RAM free, and aborted the run rather than let
    # the machine swap. That was the card's ceiling, not the model's: the RTX 5090 has
    # 32 GB. Both entries below are measured by scripts/remote/fit_remote.py, and both are
    # remote_only - a local run will fail to launch them, by design rather than by bug.
    "qwq-32b": {
        "gguf": "lmstudio-community/QwQ-32B-GGUF/QwQ-32B-Q4_K_M.gguf",
        "family": "QwQ",
        "params": "32B",
        "role": "big",
        # Measured on the RTX 5090 by scripts/remote/fit_remote.py; results/model_fit_remote.json.
        # VRAM is the DELTA across load, not the absolute figure: that box is a desktop with
        # 1.7-2.6 GB resident before any model loads.
        #   16k = 23,309 MB / 66.5 tok/s
        #   32k = 27,421 MB / 66.4 tok/s   <- chosen: no measurable cost for double the window
        #   64k = 29,153 MB / 11.2 tok/s   <- loads and answers, but decode collapses 6x
        # 64k is excluded on purpose. The card reads 31,298 MB of 32,607 MB, leaving ~1.3 GB
        # against a desktop that wants 2.1 GB, so WDDM pages GPU memory to system RAM: no
        # error, no warning, a 6x slowdown. 32k is the real ceiling on this card at f16 KV.
        "ctx": 32768,
        "kv": "f16",
        "vram_mb": 27421,
        "tok_per_s": 66.4,
        "port": 1236,
        "remote_only": True,
        "verified": True,
        "note": "the canonical long-thinking model; HARDWARE_MODEL_ASSESSMENT.md 3 rejected it at "
                "12,271 MB with 1.1 GB of RAM free, which was the 12 GB card's ceiling and not the "
                "model's. 66.4 tok/s for a 32B is about what the 7B manages locally (67.4).",
    },
    "qwen3.8-27b": {
        "gguf": "lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf",
        "family": "Qwen3.8",
        "params": "27B",
        "role": "big",
        # Measured on the RTX 5090; results/model_fit_remote.json.
        #   16k = 16,897 MB / 45.7 tok/s
        #   32k = 17,937 MB / 51.1 tok/s   <- chosen
        # The rates are a FLOOR, not a decode rate. fit_remote.py's probe is "What is 17 * 23?",
        # which this model answers in 52-64 tokens, so tok_per_s = completion_tokens / elapsed is
        # mostly prefill. The qwq-32b rows used 516 tokens and are trustworthy; these are not.
        # Re-measure with a longer probe before quoting them as throughput.
        "ctx": 32768,
        "kv": "f16",
        "vram_mb": 17937,
        "tok_per_s": 51.1,
        "port": 1236,
        "remote_only": True,
        "verified": True,
        "note": "hybrid-attention 27B; ~75% linear attention keeps the KV pool small. Thinking "
                "depth is template-controlled (reasoning_effort), unlike the R1 distills, so it is "
                "a different kind of subject rather than a drop-in swap.",
    },
    # --- The weight-space-editing subject -------------------------------------------------
    # Not a GGUF and not run locally: this model exists only to test a published intervention. Takehi et al.
    # (2026) subtract a "thinking loop" direction from 131,072 of Qwen3.5-0.8B's 0.8 billion weights and
    # report MATH-500 7.9% -> 48.1% with the share of answers hitting the 32,768-token limit falling from
    # 93.0% to 33.1%. The point of running it here is the CHANNEL split: a cap suppresses reasoning and we
    # measured lambda up to 61.5, whereas an edit that removes the loop should leave lambda near its
    # unbudgeted value.
    #
    # Served on OSC under vLLM, which resolves the architecture as Qwen3_5ForConditionalGeneration and needs
    # --reasoning-parser qwen3 for the two channels to be separable (probed: job 16108570). The variant is
    # selected by passing the Hugging Face id directly to the server, not through this entry's "gguf" field.
    "qwen3.5-0.8b": {
        "gguf": None,
        "family": "Qwen3.5",
        "params": "0.8B",
        "role": "weights-edited subject",
        "ctx": 32768,
        "kv": "f16",
        "vram_mb": 2000,          # bf16, 0.8B -- measured on an H100, not a fitted local number
        "tok_per_s": None,        # not measured yet; the probe was one short request
        "port": 8401,
        "remote_only": True,
        "verified": False,        # served once (job 16108570) but no arm has completed
        "note": "the released artefact of Takehi et al. 2026, used to ask whether REMOVING a reasoning "
                "loop in weight space avoids the relocation that SUPPRESSING it causes. Accuracy is "
                "averaged over 4 samples per problem in their report, so a single-sample arm here is "
                "compared as a trend rather than a point.",
    },
}

# Default subjects, in the order the plan runs them.
PRIMARY = "r1-distill-7b"
SECOND_FAMILY = "qwen3-4b"
SMALL = "r1-distill-1.5b"


def path_for(key: str):
    """Absolute path to the local GGUF, or None for a model that is only ever served remotely.

    qwen3.5-0.8b has no GGUF on purpose: it is the released artefact of a weight-editing paper and is served
    under vLLM from a Hugging Face id. Returning None rather than raising keeps `spec()` usable for it, and
    `available()` correctly excludes it from the locally-runnable set.
    """
    gguf = REGISTRY[key]["gguf"]
    if gguf is None:
        return None
    return MODELS_DIR / gguf


def spec(key: str) -> dict:
    """Registry entry with the absolute model path resolved (None when there is no local file)."""
    entry = dict(REGISTRY[key])
    entry["key"] = key
    entry["path"] = path_for(key)
    return entry


def available() -> list:
    return [k for k in REGISTRY if (path_for(k) is not None and path_for(k).exists())]


def budget_grid() -> list:
    """Fixed-budget grid for the Fixed Thinking Budget baseline.

    Extends past 4096 on purpose: our context is 16k-32k and the literature reports
    R1-Distill-Qwen-7B averaging ~22k generated tokens on AIME. A grid that stops at
    4096 would truncate the fixed baseline at a fraction of its natural length and
    make our gains look larger than they are.
    """
    return [512, 1024, 2048, 3072, 4096, 8192]


def adaptive_snap_grid(predictions: list, base: list | None = None) -> list:
    """A budget grid that always contains a value at or below the smallest prediction.

    The selfbudget mode snaps a predicted budget UP to a grid value, so that rounding down cannot
    truncate the reasoning the model said it needed. That is right on its own terms and it created a
    real problem: the default grid starts at 512, the model predicted 100, and so EVERY applicable
    question was run at 512 and the predicted budget was never applied at all. The measurement that
    would have decided the proposal was therefore never taken.

    This closes that hole without abandoning the round-up rule: the returned grid keeps every
    default value and adds powers of two below the smallest prediction, so a small prediction is
    applied at a small budget rather than silently promoted to 512.

    Returns the default grid unchanged when there are no predictions.
    """
    base = list(base or budget_grid())
    if not predictions:
        return base
    smallest = min(predictions)
    # Start BELOW any plausible prediction and ascend, so a prediction smaller than the first
    # power of two still lands at or just above itself instead of jumping to the default 512.
    # A prediction of 50 must be applied near 50, not at 512.
    extra, value = [], 16
    while value <= smallest:
        extra.append(value)
        value *= 2
    # One step past the smallest prediction, so that snapping UP lands on the next value rather
    # than on the default 512. Without this a prediction of 100 snapst to 512 and is never applied.
    extra.append(value)
    return sorted(set(extra) | set(base))


if __name__ == "__main__":
    print(f"{'key':<20}{'role':<15}{'ctx':>7}{'kv':>7}{'VRAM':>9}{'tok/s':>8}  present")
    for key in REGISTRY:
        entry = REGISTRY[key]
        vram = f"{entry['vram_mb']:,}" if entry.get("vram_mb") else "unverified"
        rate = f"{entry['tok_per_s']}" if entry.get("tok_per_s") else "-"
        print(f"{key:<20}{entry['role']:<15}{entry['ctx']:>7}{entry['kv']:>7}"
              f"{vram:>9}{rate:>8}  {path_for(key).exists()}")
