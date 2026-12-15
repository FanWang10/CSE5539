#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J vllm-capability
#SBATCH -o cap_%j.out
#SBATCH -e cap_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=gpu
#SBATCH --time=00:40:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# FIND THE WORKING CONFIGURATION INSTEAD OF GUESSING AT IT AGAIN.
#
# Three jobs have now failed on vLLM startup or the reasoning split, each time costing a queue wait to
# learn one fact. This job inverts that: it starts ONE server and then dumps RAW responses for several
# configurations, so the next job can be written against measurements.
#
# WHAT THE PREVIOUS LOGS ESTABLISHED:
#   - the ninja and ICC problems are fixed, but ONLY by the fallback: attempt 1 with just CC/CXX pinned
#     still failed with "Ninja build failed"; attempt 2 with VLLM_USE_FLASHINFER_SAMPLER=0 came up.
#     So the sampler must stay disabled.
#   - our probe returned reasoning_tokens=0 AND content_tokens=0 AND finish=None. That is not "the
#     thinking went into the answer channel" -- it is NOTHING came back, which is a transport or
#     request problem, not a parser problem. The previous probe's message said "the reasoning split is
#     wrong", which was a guess and may well have been wrong.
#   - the model's chat template DOES contain  thinking / <｜end▁of▁thinking｜>, so Qwen3-4B does emit thinking.
#   - vLLM 0.23 warns: "Model Runner V2 does not yet support the thinking_token_budget request
#     parameter. Set VLLM_USE_V2_MODEL_RUNNER=0 if this is required." THAT IS THE BUDGET FLAG WE
#     THOUGHT DID NOT EXIST. It makes the OSC arms comparable with the local llama.cpp
#     --reasoning-budget 2048 arms, which is the whole reason both benchmarks were being run here.

set -u
cd "$HOME/CSE5539" || exit 1
module load vllm/0.23.0 2>&1 | tail -1
export PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++
# Required for thinking_token_budget. Also keeps the engine on the path the sampler flag supports.
export VLLM_USE_V2_MODEL_RUNNER=0
export VLLM_USE_FLASHINFER_SAMPLER=0
export HF_HOME="$HOME/hf"
export FLASHINFER_WORKSPACE_BASE="$HOME/.cache/flashinfer"

PY=/apps/vllm/0.23.0/.venv/bin/python3
VLLM=/apps/vllm/0.23.0/.venv/bin/vllm
PORT=8000
MODEL=Qwen/Qwen3-4B

echo "############ STARTING SERVER (sampler off, V2 runner off) ############"
"$VLLM" serve "$MODEL" --host 127.0.0.1 --port "$PORT" \
    --max-model-len 40960 --gpu-memory-utilization 0.90 \
    --reasoning-parser qwen3 \
    > "vllm.cap.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0
for i in $(seq 1 90); do
    kill -0 "$PID" 2>/dev/null || { echo "server died"; tail -20 "vllm.cap.${SLURM_JOB_ID}.log"; exit 7; }
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "up after $((i*10))s"; break; fi
    sleep 10
done
[ "$UP" -eq 1 ] || { echo "never up"; exit 7; }
curl -s "http://127.0.0.1:${PORT}/v1/models" | head -c 200; echo

echo
echo "############ A. RAW SSE DUMP -- what does the endpoint actually send? ############"
"$PY" - <<'PY'
import json, urllib.request
req = urllib.request.Request(
    "http://127.0.0.1:8000/chat/completions",
    data=json.dumps({
        "model": "Qwen/Qwen3-4B",
        "messages": [{"role": "user", "content": "What is 2+2? Think briefly, then answer."}],
        "max_tokens": 300, "temperature": 0.0, "stream": True,
        "stream_options": {"include_usage": True},
    }).encode(),
    headers={"Content-Type": "application/json"})
raw = []
try:
    with urllib.request.urlopen(req, timeout=600) as resp:
        for line in resp:
            raw.append(line)
            if len(raw) >= 40:
                break
except Exception as exc:
    print("  request FAILED:", type(exc).__name__, exc)
print(f"  got {len(raw)} SSE lines; first 12 verbatim:")
for line in raw[:12]:
    print("   ", line[:300])
PY

echo
echo "############ B. SAME REQUEST, NON-STREAMING -- isolates transport from parsing ############"
"$PY" - <<'PY'
import json, urllib.request
req = urllib.request.Request(
    "http://127.0.0.1:8000/chat/completions",
    data=json.dumps({
        "model": "Qwen/Qwen3-4B",
        "messages": [{"role": "user", "content": "What is 2+2? Think briefly, then answer."}],
        "max_tokens": 300, "temperature": 0.0,
    }).encode(),
    headers={"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=600) as resp:
        d = json.loads(resp.read())
    msg = d["choices"][0]["message"]
    print("  keys in message:", sorted(msg.keys()))
    print("  content length:", len(msg.get("content") or ""))
    print("  reasoning_content length:", len(msg.get("reasoning_content") or ""))
    print("  finish_reason:", d["choices"][0].get("finish_reason"))
    print("  content head:", ((msg.get("content") or "")[:200]))
    print("  reasoning head:", ((msg.get("reasoning_content") or "")[:200]))
except Exception as exc:
    print("  NON-STREAM FAILED:", type(exc).__name__, exc)
PY

echo
echo "############ C. DOES thinking_token_budget EXIST AND BIND? ############"
"$PY" - <<'PY'
import json, urllib.request
def ask(budget):
    body = {"model": "Qwen/Qwen3-4B",
            "messages": [{"role": "user", "content": "What is 2+2? Think briefly, then answer."}],
            "max_tokens": 2000, "temperature": 0.0}
    if budget is not None:
        body["thinking_token_budget"] = budget
    req = urllib.request.Request("http://127.0.0.1:8000/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        d = json.loads(resp.read())
    m = d["choices"][0]["message"]
    return (d.get("usage", {}).get("completion_tokens", 0),
            len(m.get("reasoning_content") or ""), len(m.get("content") or ""))
for b in (None, 64):
    try:
        tok, rlen, clen = ask(b)
        print(f"  thinking_token_budget={b!r}: completion_tokens={tok} reasoning_chars={rlen} content_chars={clen}")
    except Exception as exc:
        print(f"  thinking_token_budget={b!r}: REJECTED {type(exc).__name__}: {str(exc)[:200]}")
PY

echo
echo "############ E. OUR OWN CLIENT, with the served model id, PRINTING THE ERROR FIELD ############"
# This is the decisive test. generate() catches every exception and stores it in result.error, so an
# empty result and a rejected request are the SAME SHAPE unless you look at that field. The previous
# probe printed only the token counts and concluded "the reasoning split is wrong" -- a guess, when the
# reason was sitting on the object it was holding.
"$PY" - <<'PY'
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc

for alias in ("Qwen/Qwen3-4B", "qwen3-4b"):
    print(f"\n  --- model={alias!r} ---")
    r = rc.generate("http://127.0.0.1:8000", "What is 2+2? Think briefly, then answer.",
                    max_tokens=400, temperature=0.0, answer_cap=40000,
                    want_logprobs=False, timeout=600, model_alias=alias)
    d = r.to_dict()
    print(f"    reasoning_tokens={d.get('reasoning_tokens')} "
          f"content_tokens={d.get('content_tokens')} finish={d.get('finish_reason')}")
    err = d.get("error")
    print(f"    ERROR FIELD: {err!r}")
    print(f"    reasoning head: {(d.get('reasoning') or '')[:120]!r}")
    print(f"    content head:   {(d.get('content') or '')[:120]!r}")
PY

echo
echo "############ D. THE PARSER QUESTION, settled by measurement rather than by name ############"
echo "  Section E prints BOTH the token counts and the error field. If the wrong alias produced a 400,"
echo "  the error field says so and the parser was never the problem."
echo "  If the RIGHT alias still gives reasoning_tokens=0 with no error, then the parser name or the"
echo "  model's thinking default is the cause, and section C's raw JSON says which."""

kill "$PID" 2>/dev/null
wait "$PID" 2>/dev/null
echo "############ DONE ############"
