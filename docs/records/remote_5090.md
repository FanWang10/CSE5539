# Running the experiments on the RTX 5090 (`--remote`)

*Added 2026-10-03. Companion to `RTX5090_RUNBOOK.md`, which covers the machine itself
(connection, installed software, task control). This file covers the **experiment
integration** and what it changes about the numbers.*

---

## 1. Why

The local subject machine is an **RX 6700 XT with 12 GB**, under a self-imposed **10 GB
cap** (`HARDWARE_MODEL_ASSESSMENT.md` §2). That cap is not a detail — it is the reason for:

| Consequence of the 10 GB cap | Where it bites |
| --- | --- |
| Q3/Q4 quantisation only; `Qwen3-8B Q4_K_M` already over at every useful context | §2, §6 |
| 16k is the ceiling at f16 KV; 32k needs `q4_0`, which is **unsafe** (see §2.1 of `HANDOFF.md`) | §2 |
| **QwQ-32B rejected outright** — 12,271 MB with 1.1 GB of system RAM free, run aborted | §3 |
| AIME arms take **~5.5 h each** (measured: 19,727 s for `aime_combined` n=120) | §8 |

The remote box has an **RTX 5090 with 32 GB**, 63.5 GB of RAM, and roughly **2.8×** the
decode rate. Everything in that table changes.

---

## 2. Architecture

One llama-server, on one budget, on one Windows scheduled task
(`llama-dsr1-8b`). Two constraints shape this and neither is optional:

1. **A process started over SSH dies with the session.** `Start-Process` looks like it
   worked — the process is alive and `/health` answers — and then the port is gone a few
   seconds later. The scheduled task is outside sshd's job object and survives.
2. **The thinking budget is a server-level flag** in llama.cpp. Request fields named
   `reasoning_budget` are silently ignored (this is why `LlamaServer` spawns one process
   per budget locally, and why the remote needs a restart per budget).

```
run_experiment.py --remote
        │
        │ make_server_for()                    ← the single place local/remote is chosen
        ▼
RemoteLlamaServer                              scripts/reasoning_client.py
        │  1. scp remote_config.json  ──────►  C:\Users\taco\llama.cpp\remote_config.json
        │  2. taskkill llama-server.exe
        │  3. schtasks /run /tn llama-dsr1-8b ─► serve_budget.cmd → serve_budget.ps1
        │  4. wait for /health AND the alias  ─► http://192.168.3.68:1236
        ▼
generate(server, ...)                          unchanged
```

`RemoteLlamaServer` subclasses `LlamaServer`, so `generate()`, `run_experiment.py`,
`run_adaptive_online.py` and the analysis scripts need **no changes at all**. Only
`make_server` had to learn about it.

**Why the config is shipped as JSON rather than quoted into the SSH command.** The model
path contains spaces, and quoting a Windows path through three layers (Python → ssh → cmd
→ PowerShell) is the kind of thing that works once and then breaks on a path shaped
differently. `scp` a small file, parse it on the far side.

**The alias check in `wait_ready()` is load-bearing.** It is the remote equivalent of
`LlamaServer.port_is_busy()`: a previous server that is slow to die still answers `/health`
on the same port, and the client would then generate at the **old** thinking budget while
the records claim the new one. `wait_ready()` therefore waits for the alias it asked for to
appear in `/v1/models`, not merely for a 200.

---

## 3. Usage

```powershell
# any runner, any mode
python -u scripts/run_experiment.py --mode greedy  --model r1-distill-7b --dataset math500 --limit 30 --remote
python -u scripts/run_experiment.py --mode sc      --model r1-distill-7b --dataset math500 --limit 30 --samples 4 --budget 1024 --remote
python -u scripts/run_experiment.py --mode adaptive --model qwq-32b      --dataset aime_combined --limit 30 --remote

# or globally for a shell
$env:CSE5539_REMOTE = "1"

# pre-flight: start, generate once, report, tear down
python -u scripts/remote/smoke_remote.py --model r1-distill-7b --budget 1024

# (re)measure the registry against the 32 GB envelope
python -u scripts/remote/fit_remote.py                       # all configured model×ctx
python -u scripts/remote/fit_remote.py --only qwq-32b --ctx 32768
```

Every run records `remote: true` and `remote_host` in `results/<run>/metadata.json`, so a
remote arm can never be mistaken for a local one after the fact.

**Prefer the retry driver for anything longer than a smoke test.** The remote server is not
guaranteed to survive an arm (see §7), and a crash otherwise costs the whole run:

```powershell
pwsh -NoProfile -File scripts/remote/run_remote_arm.ps1 `
    -Mode greedy -Model qwq-32b -Limit 30 `
    -Extra '--max-tokens 16384 --answer-cap 3000'
```

It runs `run_experiment.py --remote` with a fixed `--output`, and on exit 3 (server died)
re-runs the same arm with `--resume`, up to 8 times. `-Extra` is **one** whitespace-split
string, not a string array — `pwsh -File` cannot bind array parameters from the command line
and hands over a single element with the commas still in it, which python then rejects.

Environment overrides: `CSE5539_REMOTE_HOST`, `CSE5539_REMOTE_PORT`, `CSE5539_SSH_KEY`,
`CSE5539_KNOWN_HOSTS`, `CSE5539_REMOTE_ARGS` (extra llama.cpp argv).

---

## 4. Measured: the previously-excluded models

`results/model_fit_remote.json`, produced by `scripts/remote/fit_remote.py`. VRAM is the
**delta** in total GPU memory across load — this is a daily-driver desktop, so 1.7–2.6 GB is
resident before any model loads and an absolute reading would overstate every model by that
much.

| model | ctx | KV | VRAM delta | free RAM | decode tok/s | verdict |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| **qwq-32b** Q4_K_M (19.85 GB) | 16384 | f16 | 23,309 MB | 27.0 GB | **66.5** | runs |
| **qwq-32b** | 32768 | f16 | 27,421 MB | 27.0 GB | **66.4** | **runs — recommended ceiling** |
| **qwq-32b** | 65536 | f16 | 29,153 MB | 21.1 GB | **11.2** | loads, but decode collapses 6× |
| **qwen3.8-27b** Q4_K_M (16.81 GB) | 16384 | f16 | 16,897 MB | 32.2 GB | 45.7 † | runs |
| **qwen3.8-27b** | 32768 | f16 | 17,937 MB | 32.3 GB | 51.1 † | runs, plenty of headroom |

† **Prefill-dominated and therefore an underestimate.** The fit probe is
`What is 17 * 23?`, which a 27B model answers in 52–64 tokens, so
`tok_per_s = completion_tokens / elapsed` is mostly prefill. The QwQ rows used 516 tokens and
are trustworthy; treat the 27B rates as a floor, not a decode rate.

### QwQ-32B: what §3 of the hardware assessment actually measured

`HARDWARE_MODEL_ASSESSMENT.md` §3 rejected it after measuring **12,271 MB of GPU memory with
1.1–1.7 GB of system RAM free**, and aborted deliberately rather than let the machine swap.
That was **the 12 GB card's ceiling, not the model's** — the same checkpoint now runs with
**27 GB of RAM still free** and a **stable 66.4 tok/s at 32k**.

Note the speed: **66.4 tok/s for a 32B on the 5090 ≈ 67.4 tok/s for a 7B on the 6700 XT.**
A far more capable model at the same interactive rate.

### The 64k result is the useful negative one

At 65536 the model *does* load and *does* answer, but decode falls from 66.4 to **11.2
tok/s**. The card reads 31,298 MB used of 32,607 MB total, i.e. ~1.3 GB of headroom against
a desktop that already wants 2.1 GB. That is WDDM silently paging GPU memory to system RAM —
no error, no warning, just a 6× slowdown. **The practical ceiling for QwQ-32B here is 32k**,
and any future "it fits, so run it at 64k" reasoning should be checked against this row.

Note also that this makes the *opposite* trade to the KV-quantisation trap in `HANDOFF.md`
2.1: there, quantising the KV cache bought context at the price of silent corruption; here,
buying context by filling VRAM costs throughput. Both fail quietly.

### What a 32 GB card does not fix

QwQ-32B at **f16 KV** is what fits. The card's 32 GB is consumed by 19.85 GB of weights plus
the KV pool, so 32k is the ceiling and 64k is not usable. Closing *that* would require the
quantised KV cache — the exact thing measured as unsafe on this model family (HANDOFF 2.1).
The open question, and a genuinely interesting one, is **whether the KV-quantisation
corruption is specific to the R1-distill family or general**. It has not been tested on
QwQ-32B or Qwen3.8-27B, and it should be before either is used with a quantised cache.

---

## 5. The confound: a different llama.cpp build

This is the part that must be stated in any write-up that mixes local and remote numbers.

| | local | remote |
| --- | --- | --- |
| backend | `llama.cpp-win-x86_64-vulkan-avx2-2.46.0` | `llama.cpp` **build 11368**, Clang 20.1.8, **CUDA 13.4** |
| GPU | RX 6700 XT, 12 GB | RTX 5090, 32 GB |

Everything else in the server argv is byte-identical:

```
--ctx-size 16384 --n-gpu-layers 99 --threads 8
--cache-type-k f16 --cache-type-v f16
--flash-attn on --jinja --reasoning-format deepseek
--parallel 1 --no-warmup --alias <model> --reasoning-budget <B>
```

So a difference between a local arm and a remote arm is attributable to **(GPU, driver,
llama.cpp revision, backend)** — four things at once, not one. Two builds years apart will
not necessarily sample identically even at the same temperature.

**Consequence:** remote numbers are a *separate subject* until a reproducibility check says
otherwise. Section 6 is that check.

---

## 6. Cross-machine reproducibility check

*See `docs/REMOTE_REPRODUCIBILITY.md` for the result.*

---

## 7. Known instability: the server can die mid-arm

Observed **once**, on 2026-10-03, so treat it as real but rare until there is a second
occurrence:

> Question 16 of a 30-question QwQ-32B greedy arm. `llama-server` exited with **code 1**.
> Its own log shows nine seconds of normal generation at 60 tok/s immediately before, with no
> error, no assert and no OOM message. Nothing appears in the Windows Application log at that
> timestamp. The watchdog-ish clues on the box — a `RADAR_PRE_LEAK_64` report against
> `llama-server.exe`, corrected WHEA hardware errors, and a gaming-desktop stack of Killer
> network services and MSI Afterburner — all predate the exit by 40+ minutes and did not
> coincide with it. **The cause is not established.**

### Second occurrence, 2026-10-06: a CUDA error after a 100× decode collapse

**This one has an error message, and it explains the "stalled" arms.** `srv.log`:

```
n_gen = 2551, tg = 0.52 t/s, tg_3s = 0.80 t/s
...
n_gen = 2750, tg = 0.51 t/s, tg_3s = 0.53 t/s
CUDA error: invalid argument
  current device: 0, in function ggml_cuda_graph_evaluate_and_capture at ggml-cuda.cu:4416
  cudaGraphInstantiate(&graph->instance, &graph->graph, 0, 0, 0)
llama-server exited with code -1073740791
```

**Two things to take from it.**

1. **The failure mode is a decode collapse, not a clean death.** The server degraded to **0.51 tok/s**
   — roughly **100× slower than the ~55 tok/s this box normally does** — and stayed there for about
   five minutes while still incrementing `n_gen` by ~17 tokens every 30 seconds. **A server in this
   state is not detectable by `/health` or by `/slots`:** it answers both, reports
   `is_processing=True`, and makes progress. It only looks broken from the *rate*, which nothing in
   the pipeline was watching. That is why `qwq-32b` AIME sat at 20/120 for 349 minutes and the
   fixed arm at 170/720 for 913 minutes without any alarm.
2. **The crash is in CUDA graph capture** (`cudaGraphInstantiate`), on a `D:\a\llama.cpp\...` build
   path, so it is a prebuilt binary rather than something we compiled. **`--no-cuda-graph` is not
   available in this build** (documented below), so the obvious mitigation is not open — the honest
   position is that this is a known, unrecoverable-in-place failure and the arm must be resumed.

**Consequence for monitoring, and it is the actionable part:** a liveness check is not enough. The
watchdog should compare `n_gen` **progress per unit time** against the model's measured rate and flag
an arm whose throughput falls below some fraction of it. `/slots` returns no token counts on this
build, so the cheapest version is to poll `srv.log`'s last `print_timing` line and compute
`tg_3s` — which is exactly the number that read `0.51` while everything else looked healthy.

### Why the server would not restart: a logging lock — 2026-10-06

After the CUDA crash the scheduled task reported `SUCCESS` and the launcher's log stayed **frozen at
the crash timestamp** five hours on. The task was working perfectly; **it simply could not write
anything.** Running the launcher by hand produced the real error for the first time:

```
Out-File : The process cannot access the file 'C:\Users\taco\llama.cpp\srv.log' because it is
being used by another process.
At C:\Users\taco\llama.cpp\serve_budget.ps1:22 char:62
```

**Root cause.** The launcher serves with output **piped into the same log file it writes its Notes
to**:

```powershell
& (Join-Path $root 'llama-server.exe') ... 2>&1 |
    Out-File -FilePath $log -Append -Encoding ascii
```

`Out-File` holds `srv.log` **open for the entire life of the server process**. Normally that is fine.
But when a previous invocation is left behind — a stale `powershell.exe` or `cmd.exe` blocked on the
pipe — the file stays locked and **every later invocation dies at its first `Note`, before launching
anything.** So the task reports success, no log line is written, **no server starts**, and the cause
is invisible from the host's own artifacts, because the thing that would have recorded the failure
is the thing that is locked.

**Same shape as three earlier failures here**: the failure is unobservable precisely because the
channel that would report it is the broken one. A `srv.log` frozen at the crash time looks exactly
like "the task is not running", and I spent several rounds treating it as a launcher or task defect.

**Fix applied:** killed the stale holders and confirmed with `Add-Content` that the file was writable
again — it was. **The server still did not come up**, and ssh began alternating between ~1 s and ~10 s
responses and outright handshake timeouts, so the host is degraded beyond this bug. **Honest status:
cause identified, server not recovered, host needs attention from someone with access to it.**

**Durable fix, not yet applied:** do not pipe the server into the file the launcher writes its Notes
to. Use two files — `srv.out.log` for server stdout, `srv.log` for the launcher — or use
`Start-Process -RedirectStandardOutput`. Either removes the lock, and then a launch failure is
*reported* rather than silent.

What is established about how the system reacts, and that was the real defect:

> The runner kept going for nine more questions, writing a record per question with
> `completion_tokens: 0`, `prediction: null`, `correct: false`. In a summary those are
> **indistinguishable from nine genuine model failures**. The arm would have reported 43%
> accuracy on data that measured the runner's retry behaviour.

Two guards now exist, both described in the commit that added them:

1. `ServerDied` — raised when a generation fails *and* the server is no longer alive.
   `run_experiment.py` lets it reach `__main__`, which prints a loud message and exits **3
   without writing `summary.json`**. Absent summary is the signal: an arm whose server died has
   no valid aggregate, and `summary.json` is exactly what the analysis stages read.
2. `--resume` — continues an arm in `--output`, skipping `(budget, question)` pairs that
   already produced a real generation. Records with an error or zero tokens are **not** counted
   as complete, so a question the runner failed to ask gets asked again.

`scripts/remote/run_remote_arm.ps1` composes the two.

### Mitigations that are *not* available

* **`--no-cuda-graph` does not exist in build 11368** — it is rejected with
  `error: invalid argument: --no-cuda-graph`. Worth recording because it was the first
  suspect and would have taken a suite down at startup rather than mid-run. Verified before
  use, not after.
* The server cannot be pinned against host-side interference beyond disabling the vendor
  utilities, and that is the owner's call, not ours.

### If it recurs

The cheap isolating experiment is `scripts/remote/fit_remote.py --only qwq-32b --ctx 16384`
run on a loop: same model, same context, short generations, no runner. If that survives for an
hour, the trigger is load- or duration-dependent rather than configuration-dependent, and the
next variable to try is `--parallel 1` with a smaller `--ctx`.

---

## 8. Monitoring the remote run from a local script — the transport trap

*Added 2026-10-05, after a watcher reported "Could not resolve hostname" and would have logged it
as "no activity".*

**`ssh.exe` is not a usable transport from a local script, even though `ssh_exec` is.** On this
machine:

```
$ ssh win-5090 "echo ok"
ssh: Could not resolve hostname win-5090: No such host is known.

$ ssh 192.168.3.70 "echo ok"
wangz@192.168.3.70: Permission denied (publickey,password,keyboard-interactive).
```

`win-5090` is a **DSH host-table alias**, not an entry in `~/.ssh/config`, so the OpenSSH client
cannot resolve it; and no key is installed for the raw address. The DSH `ssh_exec` tool reaches the
host through its own table, but **a pwsh or Python script cannot call a DSH tool**.

**Why this matters more than it looks.** A monitoring script that shells out to ssh gets an empty
string and a non-zero exit. If it treats that as "the server is not generating", then a watcher
cannot distinguish:

* the model is mid-generation on a 20,000-token trace (which happens — see §9), from
* the run has died.

Those two have opposite remedies, and this project has twice committed a message claiming stages
had run when they had not, from exactly this conflation. **A failed liveness check must be
reported as UNKNOWN, never as idle.**

**The route that works is HTTP.** `scripts/remote/server_liveness.ps1` samples `/slots` twice
`SampleGapSeconds` apart and reports `is_processing`:

```
$ pwsh -NoProfile -File scripts/remote/server_liveness.ps1
slots_processing: 1 -> 1 (sampled 20s apart)
decoding: yes
$ echo $LASTEXITCODE
0
```

Exit codes are the contract: **0 = decoding, 1 = idle, 2 = UNREACHABLE (unknown, not idle).**
`/metrics` is not usable — this build was started without `--metrics` and returns HTTP 501 — and
`/slots` does not expose partial generated text, so a running generation cannot be inspected
mid-flight. To test one for degenerate repetition, either re-run that question with the text
retained, or start a server with `--metrics`.

---

## 9. Generation lengths on the big models are long and heavy-tailed

`qwq-32b` on MATH500 at `ctx=32768`, greedy, first records:

| question | completion tokens | seconds | tok/s |
| --- | --- | --- | --- |
| 14 | 2,493 | 41 | 60.8 |
| 16 | 3,669 | 61 | 60.1 |
| 18 | **20,675** | **376** | 55.0 |
| 38 | 1,566 | 28 | 56.3 |

**A quarter of generations ran past 20,000 tokens.** Decode holds a steady 55–61 tok/s throughout,
so this is not the WDDM-paging collapse (`nvidia-smi` showed 29,130 of 32,607 MiB used and 83%
utilisation, with no paging). It is simply a long-thinking 32B model on hard problems.

**Consequences for planning:**

* A per-arm ETA taken from the first two records (41–61 s) understates the true rate by ~4×. The
  observed mean over the first six records was **159 s/question**.
* `max_tokens=32768` means a single generation can occupy ~10 minutes, so **a long generation is
  indistinguishable from a hang on disk**. Watch `/slots`, not file mtimes.
* The plan totals **2,160 records**, not the arm count: each `fixed` arm is 6 budgets × 120
  questions. At the observed rate the plan is **12–20 h**, not the 1.4 h a single-arm estimate
  implies.
* Our run records store only derived counts (`completion_tokens`, `reasoning_tokens`,
  `content_tokens`) and **not the generated text**, so degenerate repetition **cannot** be ruled
  out retrospectively from the logs. `scripts/long_trace_check.py` states this limitation rather
  than implying the traces are clean.
