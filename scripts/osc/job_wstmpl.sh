#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J wstmpl
#SBATCH -o wstmpl_%j.out
#SBATCH -e wstmpl_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:50:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# Why did the reasoning parser return nothing? Two candidates:
#   (1) the model's chat template disables thinking unless a flag is passed, so there is no  thinking block
#       for ANY parser to find;
#   (2) the qwen3 parser expects a different delimiter than Qwen3.5 emits.
# The chat template settles (1) directly, and four request variants settle (2). This prints both.
set -u
cd "$HOME/CSE5539" || exit 1
PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
export VLLM_USE_V2_MODEL_RUNNER=0 VLLM_USE_FLASHINFER_SAMPLER=0
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/gcc
export HF_HOME="$HOME/.cache/huggingface"

MODEL="Qwen/Qwen3.5-0.8B"
PORT=8455

echo "=== 1. the chat template, and any thinking flag in it ==="
python - <<'PY'
import json, glob, os
hits = glob.glob(os.path.expanduser(
    "~/.cache/huggingface/hub/models--Qwen--Qwen3.5-0.8B/snapshots/*/tokenizer_config.json"))
if not hits:
    print("  tokenizer_config.json not found")
else:
    d = json.load(open(hits[0], encoding="utf-8"))
    tmpl = d.get("chat_template") or ""
    if isinstance(tmpl, list):
        tmpl = "\n".join(t.get("template", "") for t in tmpl)
    print(f"  template length: {len(tmpl)} chars")
    for kw in ("enable_thinking", "thinking", "think", "reasoning"):
        n = tmpl.count(kw)
        print(f"    occurrences of {kw!r}: {n}")
    print("\n  --- template excerpt around 'think' ---")
    i = tmpl.lower().find("think")
    print("  " + (tmpl[max(0, i - 400):i + 400].replace("\n", "\n  ") if i >= 0 else "(not found)"))
PY

echo
echo "=== 2. serve with the qwen3 parser ==="
python -m vllm.entrypoints.openai.api_server \
    --model "$MODEL" --served-model-name m --port "$PORT" \
    --max-model-len 32768 --reasoning-parser qwen3 \
    --gpu-memory-utilization 0.90 > "vllm.wstmpl.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0; start=$(date +%s)
while [ $(( $(date +%s) - start )) -lt 1800 ]; do
    kill -0 "$PID" 2>/dev/null || { echo "  server died"; break; }
    curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 && { UP=1; echo "  up after $(( $(date +%s) - start ))s"; break; }
    sleep 10
done
[ "$UP" -eq 1 ] || { tail -30 "vllm.wstmpl.${SLURM_JOB_ID}.log"; kill "$PID" 2>/dev/null; exit 1; }

echo
echo "=== 3. four request variants: which one yields a reasoning channel? ==="
python - <<PY
import json, urllib.request

def ask(label, payload):
    body = {"model": "m", "max_tokens": 1024, "temperature": 0.6, **payload}
    req = urllib.request.Request("http://127.0.0.1:${PORT}/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            d = json.loads(r.read())
    except Exception as e:
        print(f"  {label:<34} FAILED {type(e).__name__}: {e}")
        return
    msg = d["choices"][0]["message"]
    rsn = msg.get("reasoning") or ""
    ctn = msg.get("content") or ""
    print(f"  {label:<34} reasoning={len(rsn):>6} chars  content={len(ctn):>6} chars  "
          f"finish={d['choices'][0].get('finish_reason')}")

Q = "Convert the point (0,3) to polar coordinates (r,theta) with r>0."
ask("plain", {"messages": [{"role": "user", "content": Q}]})
ask("enable_thinking=True", {"messages": [{"role": "user", "content": Q}],
                             "chat_template_kwargs": {"enable_thinking": True}})
ask("enable_thinking=False", {"messages": [{"role": "user", "content": Q}],
                              "chat_template_kwargs": {"enable_thinking": False}})
ask("explicit 'think step by step'",
    {"messages": [{"role": "user", "content": Q + " Think step by step, then give the answer."}]})
PY

echo
echo "=== 4. what the raw (unparsed) completion looks like, 300 chars ==="
python - <<PY
import json, urllib.request
body = {"model": "m", "messages": [{"role": "user", "content": "What is 17*23? Think then answer."}],
        "max_tokens": 512, "temperature": 0.0}
req = urllib.request.Request("http://127.0.0.1:${PORT}/v1/chat/completions",
                             data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=900) as r:
    d = json.loads(r.read())
txt = d["choices"][0]["message"].get("content") or ""
print("  " + txt[:300].replace(chr(10), " | "))
PY

kill "$PID" 2>/dev/null
echo "=== done ==="
