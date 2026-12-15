#!/bin/bash
set -u
cd "$HOME/CSE5539" || exit 1

echo "=== the probe section actually on the cluster ==="
grep -n "PROBE\|reasoning_tokens\|max_tokens=4096\|2+2" scripts/osc/job_wsrun.sh | head -12 | sed 's/^/  /'

echo
echo "=== full probe output from the last run ==="
sed -n '/PROBE/,/ARM:/p' wsruns_16109385.out 2>/dev/null | head -20 | sed 's/^/  /'

echo
echo "=== run a standalone probe against a fresh server, printing everything ==="
# Re-use the template-probe job's approach but on a MATH question with a longer budget, and print the raw
# response shape so a zero reasoning count can be told apart from a request error.
PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
export VLLM_USE_V2_MODEL_RUNNER=0 VLLM_USE_FLASHINFER_SAMPLER=0
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/gcc
export HF_HOME="$HOME/.cache/huggingface"
echo "  (skipped here: needs a GPU; the job logs are what matter)"
