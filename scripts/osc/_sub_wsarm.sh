#!/bin/bash
set -u
cd "$HOME/CSE5539" || exit 1
B=$(sbatch --export=ALL,WHICH=base   --parsable scripts/osc/job_wsarm.sh 2>&1 | tail -1)
E=$(sbatch --export=ALL,WHICH=edited --parsable scripts/osc/job_wsarm.sh 2>&1 | tail -1)
echo "  base   -> $B"
echo "  edited -> $E"
sleep 15
squeue -M cardinal -u "$USER" -o "%.10i %.9j %.9T" | head -4
