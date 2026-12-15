$ErrorActionPreference = "Continue"
# RAM guard for the running sweep.
#
# WHY THIS EXISTS: the unbudgeted arms generate very long traces, and this machine has 30.6 GB of
# system RAM with the model resident. Monitoring showed free RAM dip to 0.6 GB during a single
# long generation. That is the same margin that forced the QwQ-32B abort earlier in this project
# (1.1 GB free, 12.2 GB VRAM), where the machine had to be stopped to avoid freezing.
#
# A dip is recoverable - free RAM came back to 3.7 GB within two minutes once the long generation
# ended - so this does NOT act on a single reading. It requires the low condition to persist across
# several consecutive polls before intervening, which distinguishes a transient spike from a real
# thrash.
#
# On intervention it stops the whole chain rather than one process: a llama-server left holding
# VRAM while its client dies would leave the machine in the state the next stage's Assert-Idle is
# designed to refuse, and a half-written generations.jsonl is still readable for the records that
# did complete.

$log = "results/_ram_guard.log"
function Log($m) { "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m | Tee-Object -FilePath $log -Append }

$THRESHOLD_GB = 0.4
$CONSECUTIVE = 3          # ~3 minutes of sustained pressure before acting
$POLL_SECONDS = 60
$deadline = (Get-Date).AddHours(12)

Log "RAM guard started; threshold $THRESHOLD_GB GB sustained over $CONSECUTIVE polls"
$low = 0
while ((Get-Date) -lt $deadline) {
    $busy = (Get-Process llama-server -ErrorAction SilentlyContinue) -or (Get-Process python -ErrorAction SilentlyContinue)
    if (-not $busy) {
        Start-Sleep -Seconds $POLL_SECONDS
        $still = (Get-Process llama-server -ErrorAction SilentlyContinue) -or (Get-Process python -ErrorAction SilentlyContinue)
        if (-not $still) { Log "sweep finished; guard exiting"; break }
    }
    $free = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
    if ($free -lt $THRESHOLD_GB) {
        $low++
        Log ("LOW RAM {0:N2} GB (strike {1}/{2})" -f $free, $low, $CONSECUTIVE)
        if ($low -ge $CONSECUTIVE) {
            Log "SUSTAINED LOW RAM - stopping the sweep to avoid a lockup"
            Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 3
            Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
            Log "stopped. Completed records are preserved in each run directory; re-run the"
            Log "remaining stages after checking free RAM."
            break
        }
    } else {
        if ($low -gt 0) { Log ("recovered: {0:N2} GB free" -f $free) }
        $low = 0
    }
    Start-Sleep -Seconds $POLL_SECONDS
}
Log "guard exiting"
