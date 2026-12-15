#!/bin/bash
# Launch the QwQ-32B budget grid: one job per budget, plus the unbudgeted reference.
#
# The grid is [128, 256, 512, 1024, 2048, 4096] plus unbudgeted. Every point runs on the same engine
# (vLLM) so the resulting curve is self-consistent -- mixing this with the llama.cpp point that produced
# the 25.8-point inversion would confound the very comparison the grid exists to make.
#
# Six GPUs in parallel is deliberate rather than wasteful: each job is a single H100 for under an hour,
# the partition has 104 H100s, and the alternative is six sequential queue waits. The user asked for the
# OSC GPUs to be used properly.
set -u
cd "$HOME/CSE5539" || exit 1

echo "=== existing QwQ jobs (do not duplicate) ==="
squeue -M cardinal -u "$USER" -o "%.10i %.10j %.9T" 2>&1 | head -4
echo

IDS=()
for B in 128 256 512 1024 2048 4096 -1; do
    J=$(sbatch -M cardinal --export=ALL,BUDGET="$B" --parsable scripts/osc/job_qwq_grid.sh 2>&1 | tail -1)
    echo "  budget=$B -> $J"
    IDS+=("$J")
    sleep 1
done
echo

sleep 12
echo "=== all my jobs ==="
squeue -M cardinal -u "$USER" -o "%.10i %.6j %.8P %.9T %.10l %R" 2>&1 | head -12
echo
echo "=== free GPUs on debug ==="
sinfo -M cardinal -p debug -h -o "%D %t" 2>&1 | awk '{if ($2=="mix-") m+=$1; if ($2=="idle") i+=$1} END {print "  mixed=" m+0 " idle=" i+0}'
