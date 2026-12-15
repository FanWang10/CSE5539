#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=osc-quota
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --time=00:05:00
#SBATCH --output=osc-quota.%j.log

# WHAT THIS ANSWERS: "how much OSC allocation do I have left?"
#
# Two different things get called "quota" at OSC and both matter, so this checks both:
#   COMPUTE ALLOCATION  charged in core-hours + GPU-hours, converted to dollars. OSCusage shows it.
#   DISK QUOTA          bytes on the project filesystem. quota -s / their portal shows it.
#
# THIS CAN RUN ON A LOGIN NODE WITHOUT SLURM. None of these commands need a GPU or a compute node,
# and OSCusage is a reporting tool, so the fast way is:
#
#     ssh tacoin@pitzer.osc.edu     # or ascend.osc.edu
#     bash ~/CSE5539/scripts/osc/check_quota.sh
#
# The #SBATCH header is here so the same file also works as `sbatch check_quota.sh` if you would
# rather keep everything in the queue. 5 minutes, no GPU, costs essentially nothing.
#
# WHY A SCRIPT AND NOT THREE COMMANDS TO TYPE: every one of these prints a wall of output, and the two
# numbers that decide whether a run is affordable ("Remaining Budget" and the disk headroom) are buried
# in it. This prints the decisive lines first.

PROJECT="${PROJECT:-PAS3526}"

echo "############################################################"
echo "#  OSC ALLOCATION AND DISK QUOTA — project $PROJECT"
echo "#  host=$(hostname)  user=$USER  $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "############################################################"
echo

echo "=== 1. WHICH PROJECTS AM I IN, AND ARE THEY ACTIVE ==="
# OSCprojects lists every project the account belongs to, its status, and its members. A project
# showing RESTRICTED or ARCHIVED cannot be charged, which looks identical to a Slurm error.
OSCprojects 2>&1 || echo "OSCprojects unavailable on this host"
echo

echo "=== 2. SLURM ACCOUNTS I MAY CHARGE — this is what --account must name ==="
# The #SBATCH --account value has to appear here, or the job is rejected at submission. This is the
# authoritative list, not the email. Two attempts because format= field names vary between Slurm
# versions and a wrong field name fails the whole command rather than that one column.
sacctmgr -n --parsable2 --noheader show assoc user="$USER" format=Account 2>/dev/null \
    | awk -F'|' 'NF && $1!="" {print "  " $1}' | sort -u \
    || sacctmgr -n show assoc user="$USER" 2>&1 | head -10 \
    || echo "  sacctmgr unavailable — check OSCprojects output above"
echo

echo "=== 3. COMPUTE BUDGET: the decisive number is 'Remaining Budget' ==="
echo "--- all charge codes, in DOLLARS (default) ---"
OSCusage -A 2>&1 | head -40 || echo "  OSCusage -A failed"
echo
echo "--- this project only, in CORE-HOURS ---"
# -H reports core-hours instead of dollars. GPU jobs are charged on TWO meters (core-hours AND
# gpu-hours), so core-hours alone understates a GPU run -- the dollars view in section 3 is the one to
# trust for "can I afford this", and this view is the one to trust for "how much wall clock".
OSCusage -P "$PROJECT" -H 2>&1 | head -30 || echo "  OSCusage -H failed"
echo

echo "=== 4. CURRENT UNBILLED USAGE THIS MONTH ==="
# -C shows charges that have NOT yet been billed. This is the number that moves while you work, so it
# is the one to check before starting a multi-hour run.
OSCusage -C -p month -P "$PROJECT" 2>&1 | head -20 || echo "  OSCusage -C failed"
echo

echo "=== 5. PERIOD TOTALS, this fiscal year to date ==="
OSCusage "$(date -u +%Y)-01-01" "$(date -u +%Y-%m-%d)" -P "$PROJECT" 2>&1 | head -25 \
    || echo "  OSCusage date-range failed"
echo

echo "=== 6. DISK QUOTA ==="
# The project filesystem holds the models and the HF cache. A full filesystem fails a job in a way
# that looks like a model-loading error, so this gets checked whenever a download is planned.
echo "--- quota -s (if the command exists) ---"
quota -s 2>&1 | head -20 || echo "  no quota command"
echo "--- df on the places we actually write ---"
for d in "$HOME" "/users/$PROJECT/$USER" "$PWD"; do
    [ -d "$d" ] && df -h "$d" 2>/dev/null | tail -1 | awk -v d="$d" '{printf "  %-28s %s used of %s (%s)\n", d, $3, $2, $5}'
done
echo "--- how much is our own stuff using ---"
[ -d "$HOME/.cache/huggingface" ] && du -sh "$HOME/.cache/huggingface" 2>/dev/null | sed 's/^/  HF cache: /' \
    || echo "  no HF cache in \$HOME yet"
[ -d "/users/$PROJECT/$USER/hf" ] && du -sh "/users/$PROJECT/$USER/hf" 2>/dev/null | sed 's/^/  project HF cache: /'

echo
echo "############################################################"
echo "# READ THIS BEFORE SPENDING ANY OF IT"
echo "############################################################"
cat <<'NOTE'
  BUDGET IS IN DOLLARS, NOT HOURS. A GPU job is charged on TWO meters at once (core-hours AND
  gpu-hours), each at its own rate, so "I have N core-hours" does not tell you what a GPU run costs.
  Section 3's dollar view is the affordable-or-not answer.

  'Remaining Budget' CAN BE NEGATIVE. That is not a bug: it means the project has already overspent
  its allocation and is running against a soft limit. Confirm with the portal before planning a long
  run, because a negative balance can mean jobs get held.

  CLASSROOM PROJECTS (PAS3526 is CSE 5539 AU2026) are usually provisioned as a class allocation with
  a finite pot meant to be shared by everyone in the course. If the number looks small, that is a
  property of the project type and not a mistake in your account.

  THE PORTAL IS AUTHORITATIVE. OCSUsage reports charges; the web portal shows the allocation:
      https://my.osc.edu/   ->  Projects, budgets and charge accounts
      https://my.osc.edu/   ->  Check usage costs for current fiscal year
  If the two ever disagree, the portal is what OSC bills against.

  WHAT OUR RUNS ACTUALLY COST is an empirical question we can now answer cheaply: submit the one-hour
  AIME arm, then run this script again and read the delta in Remaining Budget. That turns "how much do
  I have" into "how many arms can I afford", which is the number that decides the plan.
NOTE
