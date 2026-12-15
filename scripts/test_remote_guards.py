"""Regression tests for the ways a dead server was reported as a result.

No GPU, no network, no server. The properties under test are pure control flow in
`run_experiment.py` and `reasoning_client.py`, and they are exactly the properties that
failed on 2026-10-03: the remote llama-server died three times and the host rebooted once,
and each time the runner produced something that looked like a measurement.

Each case is a real, measured failure rather than a hypothetical:

  A  server dies mid-arm        the arm must raise ServerDied, not keep writing records.
                                It previously wrote 14 zero-token records that were counted
                                as 14 model failures, i.e. it would have read as ~43% accuracy.
  B  server stays alive         the arm completes and writes a summary. This is the control:
                                without it, A would pass on a runner that always raised.
  C  server.start() fails       ServerDied, not a silent `continue` to the next budget.
                                Previously a host reboot produced "ARM COMPLETE" over 7 of
                                30 questions.
  D  load_completed()           errored and zero-token records are NOT counted as done,
                                which is what makes --resume re-ask them.
  E  --resume                   finished (budget, question) pairs are not asked twice and
                                the resumed summary covers the whole arm.

Case A is also the regression test for the second bug: ServerDied subclasses RuntimeError,
so the `except Exception` that wraps each generation swallowed it and the arm "completed"
with n=4 at 100% accuracy. If that regresses, A returns "ok" instead of "ServerDied".

    python -u scripts/test_remote_guards.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_experiment as rx  # noqa: E402
from reasoning_client import RemoteSetupError, ServerDied  # noqa: E402

# The runner sleeps 6 s after each budget so the GPU can settle. Irrelevant here and it would
# add half a minute to the suite, so it is disabled for the duration.
_REAL_SLEEP = time.sleep
time.sleep = lambda *a, **k: None  # noqa: E731

LIMIT = 10


class StubServer:
    """A server whose failures are scripted.

    die_after     the server dies once it has served this many generations
    fail_calls    call indexes that fail while the server stays alive (transient errors)
    always_alive  report alive no matter what -- the host-reboot case, where the transport is
                  gone while the server process itself is genuinely unknown
    fail_start    raise from start()
    stop_raises   raise from stop(), which is what an SSH failure during cleanup looks like
    """

    def __init__(self, die_after=None, fail_start=False, fail_calls=(), always_alive=False,
                 stop_raises=False, fail_start_setup=False):
        self.die_after = die_after
        self.fail_start = fail_start
        self.fail_calls = set(fail_calls)
        self.always_alive = always_alive
        self.stop_raises = stop_raises
        self.fail_start_setup = fail_start_setup
        self.calls = 0

    @property
    def base_url(self):
        return "http://stub.invalid"

    @property
    def alias(self):
        return "stub"

    def start(self, timeout=None):
        if self.fail_start_setup:
            raise RemoteSetupError(
                "the remote host cannot run an arm -- missing the llama.cpp runtime "
                r"C:\Users\taco\llama.cpp\llama-server.exe")
        if self.fail_start:
            raise RuntimeError("ssh: connect to host 192.168.3.68 port 22: Connection timed out")
        return self

    def stop(self, grace=30):
        if self.stop_raises:
            raise RuntimeError("ssh: connect to host 192.168.3.68 port 22: Connection timed out")

    def fails(self, call_index):
        if self.die_after is not None and call_index > self.die_after:
            return True
        return call_index in self.fail_calls

    def is_alive(self):
        if self.always_alive:
            return True
        return not (self.die_after is not None and self.calls > self.die_after)


def _fake_run_generation(server, log):
    # **kwargs is deliberate, and not laziness. On 2026-10-06 a second agent changed
    # run_generation()'s signature in this same repository by adding system_prompt=; this stub
    # still named the old parameters, so every generation raised inside the caller's
    # `except Exception`, every arm recorded zero questions, and thirteen of these checks went
    # red for a reason that had nothing to do with the code under test. A stub that accepts what
    # it is handed stays a stub; a stub that mirrors a signature has to be maintained in step
    # with someone else's edits, and nothing enforces that.
    def fake(server_, row, name, args, budget, prefill=None, **kwargs):
        server_.calls += 1
        dead = server_.fails(server_.calls)
        record = {
            "dataset": name, "id": str(row.get("id")), "level": row.get("level"),
            "subject": row.get("subject"), "gold": "1",
            "prediction": None if dead else "1", "correct": not dead,
            "budget": budget,
            "completion_tokens": 0 if dead else 100,
            "reasoning_tokens": 0 if dead else 90,
            "content_tokens": 0 if dead else 10,
            "seconds": 1.0,
            "error": "simulated: connection reset by peer" if dead else None,
            "finish_reason": None if dead else "stop",
            "truncated_by_answer_cap": False,
            "mean_logprob": None, "step_entropies": [],
        }
        log.append(record)
        return record
    return fake


def run_main(server, extra=(), outdir=None):
    """Drive run_experiment.main() with the server-facing pieces stubbed.

    Returns ("ok", output), ("ServerDied", message) or ("RemoteSetupError", message) -- the
    three outcomes __main__ turns into exit 0, exit 3 and exit 4 respectively.
    """
    rx.make_server_for = lambda spec, budget, ctx=None: server
    rx.run_generation = _fake_run_generation(server, [])
    argv = ["run_experiment.py", "--mode", "greedy", "--model", "r1-distill-7b",
            "--dataset", "math500", "--limit", str(LIMIT), "--output", str(outdir)]
    argv += list(extra)
    saved = sys.argv
    sys.argv = argv
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            rx.main()
        return "ok", buffer.getvalue()
    except RemoteSetupError as exc:
        return "RemoteSetupError", str(exc)
    except ServerDied as exc:
        return "ServerDied", str(exc)
    finally:
        sys.argv = saved


results = []


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(f"{'ok  ' if condition else 'FAIL'} {name}" + (f"   [{detail}]" if detail else ""))


def read_records(folder):
    path = Path(folder) / "generations.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


tmp = Path(tempfile.mkdtemp(prefix="guards-"))
print(f"workdir: {tmp}\n")

# --- A: the server dies mid-arm -------------------------------------------------------
outcome, detail = run_main(StubServer(die_after=3), outdir=tmp / "A")
check("A server dies mid-arm -> ServerDied (not a swallowed exception)", outcome == "ServerDied", outcome)
check("A no summary.json is written for an aborted arm", not (tmp / "A" / "summary.json").exists())
check("A only the pre-crash records are on disk", len(read_records(tmp / "A")) == 3,
      f"{len(read_records(tmp / 'A'))} records")

# --- B: the control ------------------------------------------------------------------
outcome, _ = run_main(StubServer(), outdir=tmp / "B")
summary_b = json.loads((tmp / "B" / "summary.json").read_text()) if (tmp / "B" / "summary.json").exists() else {}
check("B healthy server -> arm completes", outcome == "ok", outcome)
check("B summary covers the whole arm", summary_b.get("overall", {}).get("n") == LIMIT,
      str(summary_b.get("overall", {}).get("n")))
check("B accuracy reflects the stubbed answers", summary_b.get("overall", {}).get("accuracy") == 1.0,
      str(summary_b.get("overall", {}).get("accuracy")))

# --- C: the server never starts ------------------------------------------------------
outcome, detail = run_main(StubServer(fail_start=True), outdir=tmp / "C")
check("C start failure -> ServerDied (not a silent skip)", outcome == "ServerDied", outcome)
check("C no summary.json for a start failure", not (tmp / "C" / "summary.json").exists())

# --- D: load_completed semantics -----------------------------------------------------
d = tmp / "D"
d.mkdir(parents=True)
(d / "generations.jsonl").write_text("\n".join(json.dumps(r) for r in [
    {"id": "1", "budget": -1, "completion_tokens": 100, "error": None},
    {"id": "2", "budget": -1, "completion_tokens": 0, "error": "connection reset"},
    {"id": "3", "budget": -1, "completion_tokens": 50, "error": None},
    {"id": "4", "budget": 1024, "completion_tokens": 80, "error": None},
]) + "\n")
records, done = rx.load_completed(d)
check("D errored/zero-token records are not 'done'", done == {(-1, "1"), (-1, "3"), (1024, "4")}, str(sorted(done)))
check("D errored record is not fed to the summary", [r["id"] for r in records] == ["1", "3", "4"],
      str([r["id"] for r in records]))
check("D budget is part of the completion key", (1024, "4") in done and (-1, "4") not in done)

# --- E: resume ------------------------------------------------------------------------
e = tmp / "E"
outcome_first, _ = run_main(StubServer(die_after=3), outdir=e)
before = read_records(e)
outcome_resume, _ = run_main(StubServer(), extra=("--resume",), outdir=e)
after = read_records(e)
summary_e = json.loads((e / "summary.json").read_text()) if (e / "summary.json").exists() else {}
ids = [r["id"] for r in after]
check("E first attempt aborts", outcome_first == "ServerDied", outcome_first)
check("E resume completes the arm", outcome_resume == "ok", outcome_resume)
check("E partial data was preserved", len(before) == 3, f"{len(before)} records")
check("E no question was asked twice", len(ids) == len(set(ids)), f"{len(ids)} records, {len(set(ids))} distinct")
check("E resumed summary covers the whole arm", summary_e.get("overall", {}).get("n") == LIMIT,
      str(summary_e.get("overall", {}).get("n")))
check("E no errored record survived into the summary",
      all(r.get("error") is None for r in after), f"{sum(1 for r in after if r.get('error'))} errored")

# --- F: the remote layer's own wiring -------------------------------------------------
# No SSH: subprocess is stubbed. What is checked is that a remote arm is parameter-for-
# parameter the same as a local one, because that identity is what makes the cross-machine
# comparison in docs/records/remote_reproducibility.md mean anything, and that the launch config
# reaches the host intact.

import os  # noqa: E402

import reasoning_client as rc  # noqa: E402

spec = rx.model_registry.spec("r1-distill-7b")

os.environ.pop("CSE5539_REMOTE", None)
os.environ.pop("CSE5539_REMOTE_HOST", None)
local = rc.make_server_for(spec, 1024)
check("F remote off -> LlamaServer", type(local).__name__ == "LlamaServer", type(local).__name__)

os.environ["CSE5539_REMOTE"] = "1"
remote = rc.make_server_for(spec, 1024)
check("F remote on -> RemoteLlamaServer", type(remote).__name__ == "RemoteLlamaServer",
      type(remote).__name__)
check("F base_url uses the resolved host and port",
      remote.base_url == f"http://{rc._remote_host()}:1236", remote.base_url)

# The address is NOT stable: this box was .68 for the whole project and came back as .70 after
# a DHCP lease change, at which point every remote operation silently stopped working while the
# machine was healthy. So these checks assert the RESOLUTION RULE, not a literal address -- a
# literal is exactly what made two of them fail the moment the lease moved.
_resolved = rc._resolve_ipv4(rc.REMOTE_HOSTNAME)
if _resolved:
    check("F the machine name is preferred over the hardcoded IP",
          rc._remote_host() == _resolved, f"{rc._remote_host()} (name -> {_resolved})")
else:
    check("F falls back to the last known IP when the name does not resolve",
          rc._remote_host() == rc.REMOTE_DEFAULT_HOST, rc._remote_host())

os.environ["CSE5539_REMOTE_HOST"] = "10.9.9.9"
check("F an explicit override beats the name", rc._remote_host() == "10.9.9.9", rc._remote_host())
os.environ.pop("CSE5539_REMOTE_HOST", None)
check("F remote model path mirrors the local publisher/repo layout",
      remote.remote_model == (r"C:\Users\taco\.lmstudio\models\unsloth"
                              r"\deepseek-r1-distill-qwen-7b-gguf"
                              r"\DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf"),
      remote.remote_model)


def flag_value(argv, flag):
    for index, token in enumerate(argv):
        if token == flag and index + 1 < len(argv):
            return argv[index + 1]
    return None


local_argv, remote_argv = local.command(), remote.command()
shared = ["--ctx-size", "--n-gpu-layers", "--cache-type-k", "--cache-type-v",
          "--alias", "--reasoning-budget", "--parallel", "--threads"]
mismatch = [f"{f}: {flag_value(local_argv, f)!r} != {flag_value(remote_argv, f)!r}"
            for f in shared if flag_value(local_argv, f) != flag_value(remote_argv, f)]
check("F remote argv matches local on every shared flag", not mismatch, "; ".join(mismatch))
check("F KV is f16 on the remote (q4_0 was measured to corrupt this model family)",
      flag_value(remote_argv, "--cache-type-k") == "f16"
      and flag_value(remote_argv, "--cache-type-v") == "f16",
      str(flag_value(remote_argv, "--cache-type-k")))
check("F remote binds 0.0.0.0 while local binds 127.0.0.1",
      flag_value(remote_argv, "--host") == "0.0.0.0" and flag_value(local_argv, "--host") == "127.0.0.1")

captured = {}


class _FakeCompleted:
    returncode = 0
    stdout = ""
    stderr = ""


def _fake_run(argv, **kwargs):
    captured["argv"] = argv
    captured["config"] = json.loads(Path(argv[-2]).read_text())
    return _FakeCompleted()


_real_run = rc.subprocess.run
rc.subprocess.run = _fake_run
try:
    remote._write_config()
finally:
    rc.subprocess.run = _real_run

config = captured.get("config", {})
check("F config JSON carries every launch field",
      set(config) == {"model", "alias", "ctx", "kv", "port", "budget", "extra_args", "env"},
      str(sorted(config)))
check("F config budget is the requested one", config.get("budget") == 1024, str(config.get("budget")))
check("F config points at the remote model", config.get("model") == remote.remote_model)

# The graph switch is the fix for the crash that has been killing arms, and it reaches the host
# only if it survives the config round trip. --no-cuda-graph does not exist in build 11368, so
# there is no argv fallback if this is ever dropped.
check("F the CUDA-graph workaround is shipped in the config",
      (config.get("env") or {}).get("GGML_CUDA_DISABLE_GRAPHS") == "1",
      str(config.get("env")))
check("F a caller can turn it back on deliberately",
      rc.RemoteLlamaServer(spec, budget=1024, env={}).env == {}, "env override ignored")

# Measured on the host: ConnectTimeout=12s failed, 30s succeeded in 25 s, 90s failed for real.
# A 10 s timeout thus reported a working-but-slow host as dead, and each abandoned attempt left
# sshd holding an unauthenticated session -- so the retry loop was making the host worse while
# its own output looked like proof the host was down.
check("F the ssh connect timeout allows for a ~25 s banner",
      "ConnectTimeout=45" in rc._ssh_argv(),
      str([a for a in rc._ssh_argv() if "ConnectTimeout" in a]))
check("F scp carries the same timeout, or a config copy can fail where ssh would not",
      "ConnectTimeout=45" in rc._scp_argv(),
      str([a for a in rc._scp_argv() if "ConnectTimeout" in a]))
os.environ["CSE5539_SSH_CONNECT_TIMEOUT"] = "7"
check("F the connect timeout is overridable", "ConnectTimeout=7" in rc._ssh_argv(),
      str([a for a in rc._ssh_argv() if "ConnectTimeout" in a]))
os.environ.pop("CSE5539_SSH_CONNECT_TIMEOUT", None)

check("F config is copied to the llama.cpp directory",
      any("remote_config.json" in str(a) for a in captured.get("argv", [])),
      str(captured.get("argv", [])[-1]))

os.environ.pop("CSE5539_REMOTE", None)
outcome, _ = run_main(StubServer(), extra=("--remote",), outdir=tmp / "F")
meta = json.loads((tmp / "F" / "metadata.json").read_text())
check("F --remote is recorded in metadata.json", meta.get("remote") is True, str(meta.get("remote")))
check("F metadata records the EFFECTIVE host, not just an env override",
      meta.get("remote_host") == rc._remote_host(), str(meta.get("remote_host")))
os.environ.pop("CSE5539_REMOTE", None)

# --- G: cleanup must not change the diagnosis -----------------------------------------
# stop() runs in a `finally`. If it raised there, Python would discard the exception in
# flight -- normally ServerDied -- and the process would exit 1 instead of 3, which
# run_remote_arm.ps1 reads as a permanent failure. That is precisely when the host has gone
# away, so it is precisely when the wrapper must keep waiting instead of giving up.

outcome, _ = run_main(StubServer(die_after=3, stop_raises=True), outdir=tmp / "G")
check("G a raising stop() does not replace ServerDied", outcome == "ServerDied", outcome)

outcome, _ = run_main(StubServer(stop_raises=True), outdir=tmp / "G2")
check("G a raising stop() does not fail an otherwise complete arm", outcome == "ok", outcome)
summary_g2 = json.loads((tmp / "G2" / "summary.json").read_text())
check("G the completed arm still wrote its summary", summary_g2["overall"]["n"] == LIMIT,
      str(summary_g2["overall"]["n"]))

# The remote implementation is best effort on its own, independent of the runner's guard:
# an SSH failure during teardown must not propagate out of stop().
class _FailingCompleted:
    returncode = 255
    stdout = ""
    stderr = "ssh: connect to host 192.168.3.68 port 22: Connection timed out"


_saved_run = rc.subprocess.run
rc.subprocess.run = lambda *a, **k: _FailingCompleted()
try:
    remote.stop()
    check("G RemoteLlamaServer.stop() is best effort when SSH fails", True)
except Exception as exc:                                    # pragma: no cover - failure path
    check("G RemoteLlamaServer.stop() is best effort when SSH fails", False, repr(exc))
finally:
    rc.subprocess.run = _saved_run

# --- H: the transport dies rather than the server -------------------------------------
# is_alive() deliberately reads a failed liveness probe as "unknown", not "dead", so guard A
# does not fire when the host reboots mid-arm. Without the consecutive-error guard the arm
# writes an error record for every remaining question and then announces ARM COMPLETE.

outcome, detail = run_main(StubServer(always_alive=True, fail_calls=range(1, 50)), outdir=tmp / "H")
check("H transport failures abort even while the server reports alive",
      outcome == "ServerDied", outcome)
check("H the abort names the consecutive count", "3 consecutive" in detail,
      detail.splitlines()[0][:90])
check("H no summary.json for a transport abort", not (tmp / "H" / "summary.json").exists())

outcome, _ = run_main(StubServer(fail_calls={2, 3}), outdir=tmp / "H2")
check("H isolated failures do not abort, and the counter resets on success",
      outcome == "ok", outcome)

outcome, _ = run_main(StubServer(always_alive=True, fail_calls=range(1, 50)),
                      extra=("--max-consecutive-errors", "0"), outdir=tmp / "H3")
check("H --max-consecutive-errors 0 disables the guard deliberately", outcome == "ok", outcome)

# --- I: a host that is not set up must not be retried ---------------------------------
# Measured on 2026-10-03: the host rebooted and its llama.cpp directory was gone. All 20 retry
# attempts failed at the same scp, each wrapped as ServerDied, so the wrapper waited 30 s and
# tried again -- twenty times -- against a directory that was never coming back. The
# abort-and-resume design is right for transient faults and useless for this one, and the two
# were indistinguishable until RemoteSetupError existed.

outcome, detail = run_main(StubServer(fail_start_setup=True), outdir=tmp / "I")
check("I a missing installation is RemoteSetupError, not ServerDied",
      outcome == "RemoteSetupError", outcome)
check("I the message names the path that is missing",
      "llama-server.exe" in detail or "llama.cpp" in detail, detail.splitlines()[0][:95])
check("I no summary.json for a setup failure", not (tmp / "I" / "summary.json").exists())

# The contrast is the point: a transient start failure must STILL be retryable, or fixing this
# would have broken the resume loop that the whole design depends on.
outcome_transient, _ = run_main(StubServer(fail_start=True), outdir=tmp / "I2")
check("I a transient start failure is still ServerDied, so it stays retryable",
      outcome_transient == "ServerDied", outcome_transient)

# --- J: an already-complete arm must not need a server ---------------------------------
# Measured on 2026-10-06: the plan was re-run to finish three arms, and the FIRST one already
# held 120/120 records. The runner started a server anyway -- and because the host was
# unreachable at that moment, it burned the entire 40-attempt retry budget (40 minutes) failing
# to start a server it did not need, while the same log said
# "resume: 120 records already present, 120 (budget, question) pairs already complete".
#
# The stub here FAILS to start, so this arm can only complete if the runner never asks it to.

j = tmp / "J"
j.mkdir(parents=True)
_jrows = rx.select(rx.load_dataset("math500"), LIMIT, True, 5539)
(j / "generations.jsonl").write_text("\n".join(json.dumps({
    "dataset": "math500", "id": str(r.get("id")), "level": r.get("level"),
    "subject": r.get("subject"), "gold": "1", "prediction": "1", "correct": True,
    "budget": -1, "completion_tokens": 100, "reasoning_tokens": 90, "content_tokens": 10,
    "seconds": 1.0, "error": None, "finish_reason": "stop",
    "truncated_by_answer_cap": False, "mean_logprob": None, "step_entropies": [],
}) for r in _jrows) + "\n")
outcome, detail = run_main(StubServer(fail_start=True), extra=("--resume",), outdir=j)
check("J an already-complete arm completes without starting a server", outcome == "ok", outcome)
check("J it still writes a summary covering the whole arm",
      json.loads((j / "summary.json").read_text())["overall"]["n"] == LIMIT)

# And the guard must not swallow real work: a partially-complete arm still needs the server, so
# it must still fail when the server cannot start.
k = tmp / "K"
k.mkdir(parents=True)
(k / "generations.jsonl").write_text(json.dumps({
    "dataset": "math500", "id": str(_jrows[0].get("id")), "level": _jrows[0].get("level"),
    "subject": _jrows[0].get("subject"), "gold": "1", "prediction": "1", "correct": True,
    "budget": -1, "completion_tokens": 100, "reasoning_tokens": 90, "content_tokens": 10,
    "seconds": 1.0, "error": None, "finish_reason": "stop",
    "truncated_by_answer_cap": False, "mean_logprob": None, "step_entropies": [],
}) + "\n")
outcome_partial, _ = run_main(StubServer(fail_start=True), extra=("--resume",), outdir=k)
check("J a partially-complete arm still needs the server, and still fails without it",
      outcome_partial == "ServerDied", outcome_partial)

time.sleep = _REAL_SLEEP

print()
if all(results):
    print(f"ALL PASS ({len(results)} checks)")
    raise SystemExit(0)
print(f"SOME FAILED ({results.count(False)} of {len(results)} checks)")
raise SystemExit(1)
