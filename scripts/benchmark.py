#!/usr/bin/env python3
"""Single-candidate LM Studio baseline; no third-party Python dependencies."""

import argparse
import collections
import hashlib
import json
import math
import platform
import random
import re
import statistics
import time
import urllib.request
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def extract_answer(text):
    """Read the last complete boxed answer (including nested braces) or ####."""
    answers = []
    for match in re.finditer(r"\\boxed\s*\{", text):
        depth = 1
        for i in range(match.end(), len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            if depth == 0:
                answers.append((match.start(), text[match.end():i]))
                break
    for match in re.finditer(r"####\s*([^\n]+)", text):
        answers.append((match.start(), match.group(1)))
    return max(answers, key=lambda item: item[0])[1].strip() if answers else None


def normalize(text):
    """Conservative normalization: no symbolic execution of model output."""
    text = text.strip().strip("$")
    for token in (r"\left", r"\right", r"\,", r"\!", r"\;", r"\ "):
        text = text.replace(token, "")
    text = text.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    text = re.sub(r"\s+", "", text)
    # Normalize common TeX shorthand without stripping semantically meaningful units.
    text = re.sub(r"\\frac([0-9])([0-9])", r"\\frac{\1}{\2}", text)
    return text


def rational(text):
    match = re.fullmatch(r"\\frac\{([+-]?\d+)\}\{([+-]?\d+)\}", text)
    if match:
        return Fraction(int(match[1]), int(match[2]))
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?", text):
        return Fraction(text)
    return None


def grade(prediction, gold, dataset):
    if prediction is None:
        return False
    left, right = normalize(prediction), normalize(gold)
    if dataset == "gsm8k":
        left, right = left.replace(",", ""), right.replace(",", "")
    if left == right:
        return True
    try:
        a, b = rational(left), rational(right)
        return a is not None and b is not None and a == b
    except (ValueError, ZeroDivisionError):
        return False


def get_json(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)


def generate(base_url, payload, timeout):
    """Keep partial text on errors, measure TTFT and read server token usage."""
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    result = {"content": "", "reasoning_content": "", "usage": {},
              "finish_reason": None, "ttft_seconds": None, "error": None,
              "response_model": None, "done_received": False}
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for line in response:
                if time.perf_counter() - start > timeout:
                    raise TimeoutError(f"Client wall-clock safety timeout ({timeout}s)")
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    result["done_received"] = True
                    break
                chunk = json.loads(data)
                if "error" in chunk:
                    raise RuntimeError(str(chunk["error"]))
                result["response_model"] = chunk.get("model", result["response_model"])
                if chunk.get("usage"):
                    result["usage"] = chunk["usage"]
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    content = delta.get("content") or ""
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if (content or reasoning) and result["ttft_seconds"] is None:
                        result["ttft_seconds"] = time.perf_counter() - start
                    result["content"] += content
                    result["reasoning_content"] += reasoning
                    if choice.get("finish_reason") is not None:
                        result["finish_reason"] = choice["finish_reason"]
        if not result["done_received"] or result["finish_reason"] is None:
            raise RuntimeError("Incomplete stream")
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["latency_seconds"] = time.perf_counter() - start
    return result


def distribution(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return {"n": 0}
    def percentile(p):
        position = (len(values) - 1) * p
        low, high = math.floor(position), math.ceil(position)
        return values[low] + (values[high] - values[low]) * (position - low)
    return {"n": len(values), "mean": statistics.mean(values), "median": statistics.median(values),
            "p90": percentile(.90), "p95": percentile(.95), "min": values[0], "max": values[-1],
            "stdev": statistics.stdev(values) if len(values) > 1 else 0}


def summarize(rows):
    successful = [row for row in rows if row["error"] is None]
    metrics = {"attempted": len(rows), "completed_requests": len(successful),
               "errors": len(rows) - len(successful),
               "correct": sum(row["correct"] for row in rows),
               "accuracy": sum(row["correct"] for row in rows) / len(rows),
               "missing_final_answer": sum(row["prediction"] is None for row in rows),
               "finish_reasons": dict(collections.Counter(row["finish_reason"] for row in rows)),
               "length_finish_count": sum(row["finish_reason"] == "length" for row in rows),
               "separate_reasoning_content_count": sum(bool(row["reasoning_content"]) for row in rows)}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "reasoning_tokens"):
        metrics[key] = distribution([
            (row["usage"].get("completion_tokens_details") or {}).get(key) if key == "reasoning_tokens"
            else row["usage"].get(key) for row in successful])
    for key in ("latency_seconds", "ttft_seconds", "output_chars", "output_words", "output_paragraphs", "end_to_end_tokens_per_second"):
        metrics[key] = distribution([row[key] for row in successful])
    for label, subset in (("correct", [row for row in successful if row["correct"]]),
                          ("incorrect", [row for row in successful if not row["correct"]])):
        metrics[f"{label}_completion_tokens"] = distribution([row["usage"].get("completion_tokens") for row in subset])
    return metrics


def write_summary(folder, rows, config):
    summary = {"config": config, "datasets": {}}
    for dataset in config["datasets"]:
        subset = [row for row in rows if row["dataset"] == dataset]
        if not subset:
            continue
        metrics = summarize(subset)
        for field in ("level", "subject"):
            groups = sorted({str(row[field]) for row in subset if row.get(field) is not None})
            if groups:
                metrics[f"by_{field}"] = {group: summarize([row for row in subset if str(row.get(field)) == group]) for group in groups}
        summary["datasets"][dataset] = metrics
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = ["# Local server-default baseline", "", f"Model: `{config['model']}`. Sample seed: `{config['sample_seed']}`.", "",
             "Sampling parameters and generation token limits are omitted from requests. The explicit system prompt uses Qwen's documented CoT format; this is a zero-shot, single-candidate run, not a greedy-decoding experiment.", "",
             "| Dataset | Correct / attempted | Mean output tokens | Median | P90 | Max | Mean latency (s) | Mean TTFT (s) | Errors | Length finishes |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    def number(stats, key="mean"):
        value = stats.get(key)
        return "N/A" if value is None else f"{value:.1f}"
    for dataset, metrics in summary["datasets"].items():
        tokens = metrics["completion_tokens"]
        lines.append(f"| {dataset} | {metrics['correct']}/{metrics['attempted']} ({metrics['accuracy']:.0%}) | {number(tokens)} | {number(tokens, 'median')} | {number(tokens, 'p90')} | {number(tokens, 'max')} | {number(metrics['latency_seconds'])} | {number(metrics['ttft_seconds'])} | {metrics['errors']} | {metrics['length_finish_count']} |")
    lines += ["", "## Interpretation", "",
              "- Output tokens come from API `usage.completion_tokens`. They include visible reasoning and the final answer; they are a reasoning-length proxy, not an isolated thinking-token measurement.",
              "- Independent reasoning tokens are reported only when the server exposes them. Missing fields remain unavailable rather than being replaced with zero.",
              "- Accuracy uses conservative normalized exact match, with exact rational-number equivalence. Symbolically equivalent expressions may be undercounted; this is not an official MATH evaluator.",
              "- Errors count as incorrect; latency/token distributions include completed requests only. A `length` finish is retained and reported, including any extractable answer.",
              f"- A {config['request_timeout_seconds']}s client safety timeout bounds runaway requests; timed-out text is retained and never treated as a natural stop.",
              "- End-to-end tokens/s includes prompt processing and request overhead. TTFT is measured to the first nonempty streamed text chunk. Neither is a GPU-only throughput measurement.",
              "- This small, single-run pilot is not a full-benchmark score. Default sampling can vary across runs; the seed controls question selection only.",
              "", "See `metadata.json` for the request configuration, model/server snapshots and dataset hashes; `predictions.jsonl` for every raw completion; and `summary.json` for distributions and MATH level/subject groups.", ""]
    (folder / "report.md").write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/local-defaults.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, help="Override sample count; 0 runs the full test splits")
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if args.samples is not None:
        config["samples_per_dataset"] = args.samples
    if config["samples_per_dataset"] < 0:
        parser.error("--samples must be nonnegative")
    if config["generation_overrides"]:
        parser.error("This runner measures server defaults; generation_overrides must be empty")
    folder = args.output
    if folder.exists() and any(folder.iterdir()):
        parser.error("Output directory must be new or empty; previous results will not be overwritten")
    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    jobs = []
    for dataset in config["datasets"]:
        name = f"{dataset}_test.jsonl"
        raw = (ROOT / "data" / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"Dataset checksum mismatch: {name}")
        items = [json.loads(line) for line in raw.splitlines() if line.strip()]
        count = config["samples_per_dataset"] or len(items)
        indices = random.Random(config["sample_seed"]).sample(range(len(items)), min(count, len(items)))
        jobs.extend((dataset, index, items[index]) for index in indices)
    base = config["base_url"].rstrip("/")
    models = get_json(base + "/models")
    if config["model"] not in {model["id"] for model in models["data"]}:
        raise ValueError(f"Requested model unavailable: {config['model']}")
    metadata = {"started_at": datetime.now(timezone.utc).isoformat(), "config": config,
                "python": platform.python_version(), "platform": platform.platform(),
                "dataset_manifest": manifest,
                "sample_indices": {name: [i for dataset, i, _ in jobs if dataset == name] for name in config["datasets"]},
                "effective_sampling_parameters": "Not exposed by /v1/models; inherited from server and not assumed.",
                "request_fields": ["model", "messages", "stream", "stream_options"]}
    for endpoint in ("/api/v0/models", "/api/v1/models"):
        try:
            snapshot = get_json(base.removesuffix("/v1") + endpoint)
            entries = snapshot.get("data", snapshot.get("models", []))
            metadata[endpoint] = [item for item in entries if item.get("id", item.get("key")) == config["model"]]
        except Exception as exc:
            metadata[endpoint] = {"error": str(exc)}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    rows = []
    for position, (dataset, index, item) in enumerate(jobs, 1):
        question = item["question"] if dataset == "gsm8k" else item["problem"]
        gold = extract_answer(item["answer"]) if dataset == "gsm8k" else item["answer"]
        payload = {"model": config["model"], "messages": [
            {"role": "system", "content": config["system_prompt"]},
            {"role": "user", "content": question}],
            "stream": True, "stream_options": {"include_usage": True}}
        print(f"[{position}/{len(jobs)}] {dataset}:{index} starting", flush=True)
        result = generate(base, payload, config["request_timeout_seconds"])
        prediction = extract_answer(result["content"])
        row = {"dataset": dataset, "source_index": index, "question": question, "gold": gold,
               "unique_id": item.get("unique_id"), "level": item.get("level"), "subject": item.get("subject"),
               **result, "prediction": prediction,
               "correct": result["error"] is None and grade(prediction, gold, dataset),
               "output_chars": len(result["content"]), "output_words": len(result["content"].split()),
               "output_paragraphs": len([p for p in re.split(r"\n\s*\n", result["content"]) if p.strip()]),
               "end_to_end_tokens_per_second": result["usage"].get("completion_tokens", 0) / result["latency_seconds"] if "completion_tokens" in result["usage"] else None}
        rows.append(row)
        with (folder / "predictions.jsonl").open("a") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        write_summary(folder, rows, config)
        print(f"  tokens={result['usage'].get('completion_tokens')} latency={result['latency_seconds']:.1f}s correct={row['correct']} finish={result['finish_reason']} error={result['error']}", flush=True)
    metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
