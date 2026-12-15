# REJECTED — do not cite this run

Archived and excluded from every analysis. Kept only as a record of how it misled.

## What it reports

`qwq-32b`, `--mode greedy`, MATH500. A `summary.json` reading **`n=7`, 100% accuracy, `errors: 0`**,
and a final line of `ARM COMPLETE` with exit code 0.

The first four questions went badly enough that this would have been a tempting data point for
`qwq-32b` if it had been real: L1 at 100% for 2,373 tokens/question.

## Why it is invalid

23 of 30 questions were never asked, and the run announced success anyway — through a **third,
independent** path to the same failure.

With `ServerDied` correctly propagating, the retry driver resumed twice and got 3 + 4 more real
records. On the third attempt the host itself was gone: `server.start()` failed with
`ssh: connect to host 192.168.3.68 port 22: Connection timed out`. That failure was caught by

```python
try:
    server.start()
except Exception as exc:
    print(f"  server failed: {exc}")
    continue
```

`continue` moved to the next budget, the loop ended, the summary was written from the seven
records that existed, and the process exited 0.

The host had rebooted. From two different machines on the same subnet, ports 22 / 1234 / 1236 /
3389 all timed out while **21118 (RustDesk direct IP) still answered** — a machine that is up, has
rebooted, and brought back only its auto-start services. `sshd` did not return, and the
`llama-dsr1-8b` task was created with `/sc once` so it would never have started by itself.

## What replaced it

Nothing yet; the host has not returned. `scripts/remote/ensure_host_ready.ps1` was written for
this exact failure and is waiting to be run on it: it verifies and repairs `sshd`'s startup type,
the three inbound firewall rules, and the scheduled task. Deliberately **not** a boot trigger on
the llama task — that holds 4-20 GB of VRAM on somebody's gaming desktop.

## Guard added

`server.start()` failure now raises `ServerDied` instead of `continue`ing, with a comment
explaining that skipping a budget leaves its questions unasked while the summary still reports a
complete-looking result. Aborting is recoverable because `--resume` skips the pairs that finished;
a false summary is not.

`scripts/remote/run_remote_arm.ps1` now tolerates a machine-level outage: an SSH failure is also
exit 3, so the retry loop waits 30 s and resumes, up to 20 attempts.

## The pattern

Three runs, three different code paths, one shape: **a plausible aggregate that disagrees with its
own per-question records**. `HANDOFF.md` §2.2, §3 and the `alloc-only` ablation above are the same
shape. That this project has now produced five of them, and that each was found by reading
per-question records rather than by any assertion, is itself worth stating in the paper's
methodology note.
