#!/bin/bash
#SBATCH -A PAS3526                 # CSE 5539 - Special Topics in LLMs - AU2026
#SBATCH -J ossmoke
#SBATCH -o ossmoke_%j.out
#SBATCH -e ossmoke_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=gpu
#SBATCH --time=00:15:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# WHAT THIS IS: the environment probe, on Cardinal, on ONE GPU. Fifteen minutes, almost no allocation.
#
# WHY ONE GPU AND NOT EIGHT. The template this was adapted from asked for 8 GPUs across 2 nodes, which
# is the right shape for a job that shards ONE model across 8 devices. Ours do not: every arm in this
# project serves one model at a time through vLLM, and our runner issues ONE request at a time. A
# separate node would sit idle and still be charged, because multi-node jobs are charged for whole
# nodes regardless of how many cores are used. On a classroom pot shared by a whole course, that is
# the difference between running ten arms and running two.
#
# The way to use more GPUs here is NOT one job with 8 GPUs -- it is 8 jobs with 1 GPU each, one per
# arm. That needs no code change and no tensor parallelism, and each arm's records stay clean.
#
#   submit:  sbatch job_cardinal_smoke.sh
#   read:    cat ossmoke_<jobid>.out

set -x
echo "=============================================================="
echo "WHERE AM I, AND WHAT DID I GET"
echo "=============================================================="
echo "host=$(hostname)  job=${SLURM_JOB_ID}  cluster=${SLURM_CLUSTER_NAME}"
echo "account=${SLURM_JOB_ACCOUNT}  partition=${SLURM_JOB_PARTITION}"
echo "home=$HOME  pwd=$(pwd)  tmpdir=$TMPDIR"
echo
df -h "$HOME" . "${TMPDIR:-/tmp}" 2>/dev/null | head -10
echo
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv
echo
echo "--- CUDA toolkit ---"
module load cuda 2>&1 | tail -2
nvcc --version 2>/dev/null | tail -2 || echo "  nvcc not on PATH after module load cuda"

echo
echo "=============================================================="
echo "IS THERE INTERNET FROM THIS COMPUTE NODE"
echo "=============================================================="
# THE ONE THAT CHANGES THE PLAN. If a compute node cannot reach HuggingFace, every model has to be
# downloaded once elsewhere into project storage before any arm can start.
for url in https://huggingface.co https://pypi.org https://github.com; do
    if timeout 20 curl -sI "$url" >/dev/null 2>&1; then echo "REACHABLE   $url"
    else echo "UNREACHABLE $url"; fi
done

echo
echo "=============================================================="
echo "WHAT SOFTWARE IS LOADABLE"
echo "=============================================================="
echo "--- module avail, filtered ---"
module avail 2>&1 | grep -Ei "vllm|pytorch|python|cuda|conda|uv|ollama" | head -40
echo
echo "--- python packages, if any interpreter has them ---"
python3 - <<'PY' 2>&1 | head -20
import sys
print("executable:", sys.executable, sys.version.split()[0])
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
        print(f"vram free {free/1e9:.1f} GB of {total/1e9:.1f} GB")
except Exception as exc:
    print("torch check failed:", type(exc).__name__, exc)
PY

echo
echo "=============================================================="
echo "IS THE REPO WHERE WE EXPECT IT"
echo "=============================================================="
git --version 2>&1
ls -d "$HOME/CSE5539" 2>&1 && git -C "$HOME/CSE5539" log --oneline -1 2>&1
echo "--- HF cache ---"
ls -ld "$HOME/.cache/huggingface" 2>&1
du -sh "$HOME/.cache/huggingface" 2>/dev/null
echo "--- project storage ---"
ls -ld "/users/PAS3526/${USER}" 2>&1
echo
echo "=============================================================="
echo "DONE — send this whole log back"
echo "=============================================================="
