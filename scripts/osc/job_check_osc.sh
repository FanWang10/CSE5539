#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=osc-check
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --gpus-per-node=1
#SBATCH --time=00:15:00
#SBATCH --output=osc-check.%j.log

# WHAT THIS JOB IS FOR: to print the facts every later job depends on, BEFORE any of them is trusted.
# Each of the five sections below answers a question that would otherwise waste a day if assumed wrong.
#
#   submit:  sbatch job_check_osc.sh
#   read:    cat osc-check.<jobid>.log
#
# Deliberately 15 minutes and one GPU: this is a probe, not a run.

set -x
echo "=============================================================="
echo "1. WHERE AM I"
echo "=============================================================="
echo "host=$(hostname)  job=${SLURM_JOB_ID}  cluster=${SLURM_CLUSTER_NAME}"
echo "account=${SLURM_JOB_ACCOUNT}  partition=${SLURM_JOB_PARTITION}"
echo "home=$HOME  cwd=$(pwd)  tmpdir=$TMPDIR"
echo
echo "--- disk ---"
df -h "$HOME" . "$TMPDIR" 2>/dev/null | head -20
echo
echo "--- is my project directory there? ---"
ls -ld "/users/PAS3526/${USER}" 2>&1
ls -ld "$HOME" 2>&1
echo "quota (if the command exists):"
which quota >/dev/null 2>&1 && quota -s 2>&1 | head -10 || echo "no quota command"

echo
echo "=============================================================="
echo "2. WHAT GPU DID I ACTUALLY GET"
echo "=============================================================="
# --gpus-per-node=1 does NOT pin the model. This prints what the scheduler chose, which decides
# which of our models can fit at all.
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv
echo
nvidia-smi | head -20

echo
echo "=============================================================="
echo "3. IS THERE INTERNET FROM THIS NODE"
echo "=============================================================="
# THIS IS THE ONE THAT CHANGES THE PLAN. If a compute node cannot reach HuggingFace, every model has
# to be downloaded once on a login/data-transfer node into project storage before any run.
for url in https://huggingface.co https://pypi.org https://github.com; do
    if timeout 20 curl -sI "$url" >/dev/null 2>&1; then
        echo "REACHABLE   $url"
    else
        echo "UNREACHABLE $url"
    fi
done

echo
echo "=============================================================="
echo "4. WHAT SOFTWARE IS ACTUALLY LOADABLE"
echo "=============================================================="
module load cuda 2>&1 && echo "cuda module OK: $(which nvcc)"
nvcc --version 2>&1 | tail -2
echo
echo "--- module avail (filtered to what we need) ---"
module avail 2>&1 | grep -Ei "vllm|pytorch|python|cuda|conda|uv|ollama" | head -40
echo
echo "--- python and packages, if importable ---"
python3 --version 2>&1
python3 - <<'PY' 2>&1 | head -20
import sys
print("executable:", sys.executable)
for mod in ("torch", "vllm", "transformers", "datasets"):
    try:
        m = __import__(mod)
        print(f"{mod:14s} {getattr(m, '__version__', '?')}")
    except Exception as exc:
        print(f"{mod:14s} NOT IMPORTABLE ({type(exc).__name__})")
try:
    import torch
    print("torch.cuda.is_available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        print("device:", torch.cuda.get_device_name(0))
        free, total = torch.cuda.mem_get_info()
        print(f"vram free {free / 1e9:.1f} GB of {total / 1e9:.1f} GB")
except Exception as exc:
    print("torch check failed:", type(exc).__name__, exc)
PY

echo
echo "=============================================================="
echo "5. CAN I SEE THE REPO AND A MODEL CACHE"
echo "=============================================================="
echo "--- git ---"
git --version 2>&1
echo "--- existing HF cache, if any ---"
ls -ld "$HOME/.cache/huggingface" 2>&1
du -sh "$HOME/.cache/huggingface" 2>/dev/null | head -3
echo "--- anything in project storage already? ---"
ls -la "/users/PAS3526/${USER}" 2>&1 | head -15

echo
echo "=============================================================="
echo "DONE. Send this whole log back."
echo "=============================================================="
