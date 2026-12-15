#!/usr/bin/env python3
"""Streaming reasoning client and server lifecycle for the budget-constrained experiments.

Two things live here because every later stage needs both:

* ``LlamaServer`` — launches ``llama-server`` for one (model, thinking budget) pair.
  The thinking budget is a **server-level** flag on this build, so a distinct process is
  required per budget. Request fields such as ``reasoning_budget`` are silently ignored.
* ``generate`` — one streamed generation, returning the thinking trace and the answer
  separately, plus per-token log-probabilities of the thinking tokens.

Confidence measurement is the reason this client exists rather than reusing
``benchmark.py``: the difficulty estimator needs token-level confidence over the
*reasoning* trace, and the server does return logprobs for those tokens.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER_EXE = BACKEND / "llama-server.exe"
MODELS_DIR = Path.home() / ".lmstudio/models"

# Measured fit data lives in results/model_fit.json; these are the fallbacks.
DEFAULT_CTX = 16384
# f16, NOT q4_0. A quantized KV cache silently corrupted this model family: q4_0 produced
# token salad ('222222222222<think> Okay, so so...') and runs that never terminated, while
# q8_0 failed to load at all (HANDOFF.md 2.1). Every registry entry passes ``kv``
# explicitly, so this default should never be reached - it is f16 so that reaching it by
# accident is safe rather than silently wrong.
DEFAULT_KV = "f16"

ROOT = Path(__file__).resolve().parents[1]

# --- Remote execution on the RTX 5090 box ("win-5090", 192.168.3.68) -------------------
#
# The remote box runs llama-server under a Windows scheduled task rather than as a child of
# this process. That is not a preference: a process started over an SSH session is killed
# when the session ends, so the server answers /health for a few seconds and then the port
# is simply gone. A scheduled task is not inside sshd's job object and survives.
#
# The thinking budget is a server-level flag in llama.cpp, so one task serves exactly one
# budget and changing it costs a restart (~12 s to reload the 8B).
# The box has been .68 for the whole project and then came back as .70 after a reboot two days
# later: DHCP moved it, and every remote operation silently stopped working while the machine
# was perfectly healthy. So the stable identifier is the NAME; the IP is only a fallback for
# when the resolver is not answering.
REMOTE_HOSTNAME = "desktop-m3lqmha"
REMOTE_DEFAULT_HOST = "192.168.3.70"
REMOTE_DEFAULT_PORT = 1236
REMOTE_TASK = "llama-dsr1-8b"
REMOTE_LLAMA_DIR = r"C:\Users\taco\llama.cpp"
REMOTE_MODELS_DIR = r"C:\Users\taco\.lmstudio\models"
REMOTE_SSH_USER = "taco"

# Environment handed to the server process on the host. Not a preference: this is the measured
# cause of the crash that has been killing arms since the beginning.
#
#   2026-10-06 06:38:53  llama-server exited with code -1073740791
#     CUDA error: invalid argument
#       current device: 0, in function ggml_cuda_graph_evaluate_and_capture
#       cudaGraphInstantiate(&graph->instance, graph->graph, 0, 0, 0)
#
# 0xC0000409 is STATUS_STACK_BUFFER_OVERRUN, a fast-fail, and it fired after throughput had
# already collapsed from ~60 tok/s to 0.5. That is why every previous investigation looked at
# load, duration and thermals: the visible symptom was a server that got slow and then vanished,
# and only the server's own log names the mechanism.
#
# GGML_CUDA_DISABLE_GRAPHS is the supported escape and build 11368 supports it -- the string is
# in ggml-cuda.dll. The obvious flag, --no-cuda-graph, does NOT exist in this build (rejected
# with "invalid argument"), so the environment is the only lever available.
#
# CUDA graphs reduce kernel-launch overhead, which is worth least exactly where it is used here:
# one request at a time on a fast card. Trading a few percent of throughput against a crash that
# costs an entire arm is not close.
REMOTE_DEFAULT_ENV = {
    "GGML_CUDA_DISABLE_GRAPHS": "1",
}


def remote_enabled() -> bool:
    """Whether runners should target the 5090 instead of the local card.

    Set ``CSE5539_REMOTE=1`` in the environment, or pass ``--remote`` to a runner.
    """
    return os.environ.get("CSE5539_REMOTE", "").strip().lower() in ("1", "true", "yes", "on")


def _remote_host() -> str:
    """Resolve the host once, preferring stability over a hardcoded address.

    Order: an explicit CSE5539_REMOTE_HOST, then the machine name, then the last known IP.

    The name is what survives a DHCP lease. This box was .68 for the whole project and then
    came back as .70 two days later, at which point every remote operation silently stopped
    working -- the machine was healthy, the address was simply gone. The IP stays as a
    fallback for when the resolver is not answering.
    """
    override = os.environ.get("CSE5539_REMOTE_HOST")
    if override:
        return override
    name = os.environ.get("CSE5539_REMOTE_NAME", REMOTE_HOSTNAME)
    return _resolve_ipv4(name) or REMOTE_DEFAULT_HOST


def _resolve_ipv4(name: str) -> str | None:
    """IPv4 address for a hostname, or None.

    IPv4 only, deliberately: ``desktop-m3lqmha`` also resolves to four IPv6 addresses, and ssh
    tries resolved addresses in order, so a plain getaddrinfo()[0] could hand it an IPv6
    address that is not reachable from here and turn a working connection into a hang.
    """
    import socket

    try:
        infos = socket.getaddrinfo(name, None, socket.AF_INET, socket.SOCK_STREAM)
    except Exception:
        return None
    return infos[0][4][0] if infos else None


def _connect_timeout() -> str:
    """Seconds to allow for the TCP connect AND the SSH banner exchange.

    Measured on 2026-10-06, against the same host seconds apart:

        ConnectTimeout=12s -> FAIL   (gave up at 12.1 s)
        ConnectTimeout=30s -> OK     (took 25 s)
        ConnectTimeout=90s -> FAIL   (a genuine no-banner)

    The banner can take ~25 seconds to arrive. A 10-second timeout therefore reported a
    working-but-slow host as a dead one -- and every abandoned attempt left sshd holding an
    unauthenticated session, so retrying aggressively made the host's behaviour worse, which
    then looked like confirmation that it was down.

    That misreading is expensive in a specific way: it is indistinguishable, in the retry loop's
    output, from the genuine failure in the third line above. Waiting long enough tells them
    apart; retrying quickly does not.
    """
    return os.environ.get("CSE5539_SSH_CONNECT_TIMEOUT", "45")


def _ssh_argv(host: str | None = None) -> list:
    key = os.environ.get("CSE5539_SSH_KEY", str(ROOT / "taco.local/.ssh/dsh-68-ed25519"))
    known = os.environ.get("CSE5539_KNOWN_HOSTS", str(ROOT / "taco.local/.ssh/known_hosts"))
    return [
        "ssh", "-i", key,
        "-o", "IdentitiesOnly=yes",
        "-o", f"UserKnownHostsFile={known}",
        "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={_connect_timeout()}",
        f"{REMOTE_SSH_USER}@{host or _remote_host()}",
    ]


def _scp_argv() -> list:
    key = os.environ.get("CSE5539_SSH_KEY", str(ROOT / "taco.local/.ssh/dsh-68-ed25519"))
    known = os.environ.get("CSE5539_KNOWN_HOSTS", str(ROOT / "taco.local/.ssh/known_hosts"))
    return [
        "scp", "-i", key,
        "-o", "IdentitiesOnly=yes",
        "-o", f"UserKnownHostsFile={known}",
        "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={_connect_timeout()}",
    ]


class GenerationError(RuntimeError):
    pass


class ServerDied(RuntimeError):
    """The server process vanished in the middle of an arm.

    Exists because of a measured failure, not a hypothetical one: on 2026-10-03 the remote
    llama-server exited (code 1, no message in its log) while generating question 16 of a
    QwQ-32B arm, and the runner carried on for nine more questions. Each of those wrote a
    record with ``completion_tokens: 0``, ``prediction: null`` and ``correct: false`` --
    indistinguishable, in the summary, from nine genuine model failures. The arm would have
    reported 43% accuracy on data that measured the runner's retry behaviour.

    A dead server is not a model result. Callers must abort, not accumulate.

    Being transient is the point: the retry wrapper waits and resumes, and that is correct for
    a crash, a reboot, or a flapping network.
    """


class RemoteSetupError(RuntimeError):
    """The remote host is not set up to run an arm at all, and retrying cannot help.

    Measured on 2026-10-03: the host rebooted and ``C:\\Users\\taco\\llama.cpp`` was gone --
    binaries and launchers together. Every one of the 20 retry attempts failed at
    ``scp: dest open "C:/Users/taco/llama.cpp/remote_config.json": No such file or directory``,
    and each failure was wrapped as ServerDied, so the wrapper waited 30 s and tried again
    against a directory that was never coming back.

    The abort-and-resume design is right for transient faults and wrong for this one, and the
    two are indistinguishable from the outside. So this class exists to be distinguishable:
    it is raised BEFORE any server work, it is never retried, and it names the missing path.
    """


@dataclass
class Generation:
    reasoning: str = ""
    content: str = ""
    reasoning_logprobs: list = field(default_factory=list)
    content_logprobs: list = field(default_factory=list)
    completion_tokens: int = 0
    prompt_tokens: int = 0
    finish_reason: str | None = None
    ttft_seconds: float | None = None
    seconds: float = 0.0
    error: str | None = None
    truncated_by_answer_cap: bool = False

    @property
    def reasoning_tokens(self) -> int:
        """Approximate thinking tokens, since usage is not split by channel."""
        return len(self.reasoning_logprobs) or max(0, round(len(self.reasoning) / 4))

    @property
    def content_tokens(self) -> int:
        return len(self.content_logprobs) or max(0, round(len(self.content) / 4))

    @property
    def mean_logprob(self) -> float | None:
        values = [item["logprob"] for item in self.reasoning_logprobs if item.get("logprob") is not None]
        return statistics.mean(values) if values else None

    @property
    def perplexity(self) -> float | None:
        mean = self.mean_logprob
        return math.exp(-mean) if mean is not None else None

    def step_entropies(self, bins: int = 4) -> list:
        """Mean predictive entropy over equal-length chunks of the thinking trace.

        Used as the step-level stability signal: an entropy trace that flattens
        suggests the model has stopped revising its reasoning.
        """
        if not self.reasoning_logprobs:
            return []
        size = max(1, len(self.reasoning_logprobs) // bins)
        out = []
        for start in range(0, len(self.reasoning_logprobs), size):
            chunk = self.reasoning_logprobs[start:start + size]
            if not chunk:
                continue
            entropies = [_entropy(item) for item in chunk]
            entropies = [e for e in entropies if e is not None]
            if entropies:
                out.append(round(statistics.mean(entropies), 4))
        return out

    def to_dict(self) -> dict:
        return {
            "reasoning": self.reasoning, "content": self.content,
            "completion_tokens": self.completion_tokens,
            "prompt_tokens": self.prompt_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "content_tokens": self.content_tokens,
            "finish_reason": self.finish_reason, "ttft_seconds": self.ttft_seconds,
            "seconds": self.seconds, "error": self.error,
            "mean_logprob": self.mean_logprob, "perplexity": self.perplexity,
            "step_entropies": self.step_entropies(),
            "truncated_by_answer_cap": self.truncated_by_answer_cap,
        }


def _entropy(entry: dict) -> float | None:
    """Predictive entropy over the returned top-k alternatives."""
    tops = entry.get("top_logprobs") or []
    if not tops:
        return None
    probs = [math.exp(t["logprob"]) for t in tops if t.get("logprob") is not None]
    total = sum(probs)
    if total <= 0:
        return None
    probs = [p / total for p in probs]
    return -sum(p * math.log(p) for p in probs if p > 0)


class LlamaServer:
    """Launch and tear down one llama-server process for a (model, budget) pair."""

    def __init__(self, model_path, alias, port=1246, ctx=DEFAULT_CTX, kv=DEFAULT_KV,
                 budget=-1, gpu_layers=99, threads=8, extra_args=None):
        self.model_path = Path(model_path)
        self.alias = alias
        self.port = port
        self.ctx = ctx
        self.kv = kv
        self.budget = budget
        self.gpu_layers = gpu_layers
        self.threads = threads
        self.extra_args = list(extra_args or [])
        self.proc = None
        self.transcript = []

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def command(self) -> list:
        return [
            str(SERVER_EXE), "--model", str(self.model_path),
            "--host", "127.0.0.1", "--port", str(self.port),
            "--ctx-size", str(self.ctx), "--n-gpu-layers", str(self.gpu_layers),
            "--threads", str(self.threads),
            "--cache-type-k", self.kv, "--cache-type-v", self.kv,
            "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
            "--parallel", "1", "--no-warmup", "--alias", self.alias,
            "--reasoning-budget", str(self.budget),
            *self.extra_args,
        ]

    def is_alive(self) -> bool:
        """Whether the server process is still running.

        Consulted after a failed generation so a dead server aborts the arm instead of being
        recorded as a model failure (see ServerDied).
        """
        return self.proc is not None and self.proc.poll() is None

    def port_is_busy(self) -> bool:
        """True when something is already listening on our port.

        Worth checking explicitly, because wait_ready() only asks whether SOMETHING answers
        /health on this port. An orphaned server from an earlier job satisfies that while the
        process just launched failed to bind and exits - so start() would return success, the
        client would talk to the wrong server with the wrong reasoning budget, and two servers
        would be resident at once. That is exactly how an earlier AIME run stalled the machine
        at 3.0 GB free RAM while writing no records at all.
        """
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(2)
            return probe.connect_ex(("127.0.0.1", self.port)) == 0

    def start(self, timeout=600):
        if not self.model_path.exists():
            raise FileNotFoundError(f"model not found: {self.model_path}")
        if self.port_is_busy():
            raise GenerationError(
                f"port {self.port} is already in use, so a server is still running. Refusing to "
                f"start a second one: two servers exhaust RAM, and the client would silently talk "
                f"to the old server's configuration instead of this one. Stop the existing "
                f"llama-server first."
            )
        self.proc = subprocess.Popen(self.command(), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        if not self.wait_ready(timeout):
            self.stop()
            raise GenerationError(f"server did not become ready: {self.alias}")
        return self

    def wait_ready(self, timeout=600):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(self.base_url + "/health", timeout=3) as response:
                    if response.status == 200:
                        return True
            except Exception:
                time.sleep(2)
        return False

    def stop(self, grace=30):
        if self.proc is None:
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.proc = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False


class RemoteLlamaServer(LlamaServer):
    """A llama-server on the RTX 5090 box, driven over SSH.

    Presents the same surface as :class:`LlamaServer` (``base_url``, ``alias``, ``start``,
    ``stop``, context manager) so ``generate()`` and every runner work unchanged - only the
    lifecycle differs.

    ``model_path`` is the *local* path and is used only for a friendly existence check. The
    remote resolves its own copy by joining ``REMOTE_MODELS_DIR`` with the registry's
    relative ``gguf``, because both machines use the same publisher/repo layout, so a
    registry entry needs no remote-specific duplicate.

    Why the 5090 at all: the local card is a 12 GB RX 6700 XT under a self-imposed 10 GB
    cap, which is what forces Q3/Q4 quantisation, f16-at-16k ceilings and the exclusion of
    anything 27B-class (HARDWARE_MODEL_ASSESSMENT.md 2-3). The remote has 32 GB and roughly
    three times the decode rate, so the same arms cost a third of the wall clock and the
    previously-excluded models become available.
    """

    def __init__(self, spec: dict, budget: int = -1, ctx: int | None = None,
                 host: str | None = None, port: int | None = None,
                 alias: str | None = None, extra_args: list | None = None,
                 env: dict | None = None):
        self.spec = dict(spec)
        self.key = spec["key"]
        self.model_path = Path(spec["path"])          # local path; existence check only
        self.remote_model = REMOTE_MODELS_DIR + "\\" + str(spec["gguf"]).replace("/", "\\")
        self.alias = alias or self.key
        self.host = host or _remote_host()
        self.port = int(port or os.environ.get("CSE5539_REMOTE_PORT", REMOTE_DEFAULT_PORT))
        self.ctx = int(ctx or spec["ctx"])
        self.kv = spec.get("kv") or DEFAULT_KV
        self.budget = budget
        self.gpu_layers = 99
        self.threads = 8
        # Environment for the server process. See REMOTE_DEFAULT_ENV for the crash this exists
        # to avoid; `env` overrides the default wholesale rather than merging, so a caller that
        # wants graphs back can pass an empty dict and mean it.
        self.env = dict(REMOTE_DEFAULT_ENV) if env is None else dict(env)
        # Extra llama.cpp argv, for stability flags such as --no-cuda-graph. Settable per
        # call or for a whole shell, because a suspected driver/kernel interaction is worth
        # testing without editing a suite.
        self.extra_args = (list(extra_args) if extra_args is not None
                           else os.environ.get("CSE5539_REMOTE_ARGS", "").split())
        self.proc = None                              # the scheduled task owns the process
        self.transcript = []
        self.server_log = ""

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def command(self) -> list:
        """The argv the remote task runs. Kept for logging and reproducibility."""
        return [
            "llama-server.exe", "--model", self.remote_model,
            "--host", "0.0.0.0", "--port", str(self.port),
            "--ctx-size", str(self.ctx), "--n-gpu-layers", str(self.gpu_layers),
            "--threads", str(self.threads),
            "--cache-type-k", self.kv, "--cache-type-v", self.kv,
            "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
            "--parallel", "1", "--no-warmup", "--alias", self.alias,
            "--reasoning-budget", str(self.budget),
        ]

    def _ssh(self, remote_command: str, timeout: int = 180) -> str:
        proc = subprocess.run(_ssh_argv(self.host) + [remote_command],
                              capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0:
            raise GenerationError(
                f"remote command failed (exit {proc.returncode}): {remote_command}\n"
                f"{proc.stderr.strip()}")
        return proc.stdout

    def _write_config(self):
        """Ship the launch config as JSON, then let the remote launcher read it.

        Copied with scp rather than quoted into an SSH command line: the model path
        contains spaces, and quoting a Windows path through three layers (this process ->
        ssh -> cmd -> powershell) is exactly the kind of thing that works once and then
        breaks on a path with a different shape.
        """
        import tempfile

        cfg = {"model": self.remote_model, "alias": self.alias, "ctx": self.ctx,
               "kv": self.kv, "port": self.port, "budget": self.budget,
               "extra_args": list(self.extra_args), "env": dict(self.env)}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as handle:
            json.dump(cfg, handle, indent=2)
            local = handle.name
        try:
            proc = subprocess.run(
                _scp_argv() + [local,
                               f"{REMOTE_SSH_USER}@{self.host}:{REMOTE_LLAMA_DIR}/remote_config.json"],
                capture_output=True, text=True, timeout=120)
            if proc.returncode != 0:
                raise GenerationError(f"could not copy remote_config.json: {proc.stderr.strip()}")
        finally:
            Path(local).unlink(missing_ok=True)

    def _kill_remote(self):
        """Best effort. See stop() for why this must not raise."""
        try:
            self._ssh("taskkill /IM llama-server.exe /F 2>nul & exit 0")
        except Exception as exc:
            print(f"      [remote] could not kill llama-server.exe: {exc}", flush=True)

    def stop(self, grace: int = 30):
        """Tear the server down. Best effort, and deliberately never raises.

        Called from a `finally` in every runner, which is what makes raising here dangerous:
        the moment the host goes away -- exactly when the arm is aborting with ServerDied --
        an SSH failure in cleanup would REPLACE that exception with a GenerationError.
        __main__ catches only ServerDied, so the process would exit 1 instead of 3, and
        scripts/remote/run_remote_arm.ps1 treats anything but 3 as a permanent failure and
        gives up rather than waiting for the host to return.

        Cleanup must not be able to change the diagnosis of the thing it is cleaning up after.
        """
        for label, action in (
            ("end the scheduled task", f"schtasks /end /tn {REMOTE_TASK} 2>nul & exit 0"),
            ("kill llama-server.exe", "taskkill /IM llama-server.exe /F 2>nul & exit 0"),
        ):
            try:
                self._ssh(action, timeout=60)
            except Exception as exc:
                print(f"      [remote] could not {label}: {exc}", flush=True)
        time.sleep(2)

    def start(self, timeout: int = 600):
        # One probe for all three, deliberately: on this host a connection costs ~45 s of
        # spacing because sshd throttles under churn, so spending three round trips to learn
        # three facts is not affordable. Checked BEFORE anything is launched so a host that
        # cannot possibly run an arm fails immediately with the path that is missing, rather
        # than 20 times with "the server died".
        server_exe = REMOTE_LLAMA_DIR + r"\llama-server.exe"
        launcher = REMOTE_LLAMA_DIR + r"\serve_budget.cmd"
        probe = self._ssh(
            f'if exist "{self.remote_model}" (echo MODEL=yes) else (echo MODEL=no)'
            f' & if exist "{server_exe}" (echo BIN=yes) else (echo BIN=no)'
            f' & if exist "{launcher}" (echo LAUNCHER=yes) else (echo LAUNCHER=no)').strip()

        missing = []
        if "MODEL=no" in probe:
            missing.append(f"the model {self.remote_model}")
        if "BIN=no" in probe:
            missing.append(f"the llama.cpp runtime {server_exe}")
        if "LAUNCHER=no" in probe:
            missing.append(f"the launcher {launcher}")
        if missing:
            raise RemoteSetupError(
                "the remote host cannot run an arm -- missing " + "; ".join(missing)
                + f"\n  push the tooling:  scp -i <key> scripts/remote/install_llama_cpp.ps1 "
                  f"scripts/remote/install_llama_cpp.cmd scripts/remote/serve_budget.ps1 "
                  f"scripts/remote/serve_budget.cmd scripts/remote/remote_config.json "
                  f"{REMOTE_SSH_USER}@{self.host}:{REMOTE_LLAMA_DIR}/"
                + f"\n  install runtime:   schtasks /run /tn llama-install   (or run "
                  f"{REMOTE_LLAMA_DIR}\\install_llama_cpp.cmd)"
                + f"\n  then repair:       powershell -File {REMOTE_LLAMA_DIR}\\ensure_host_ready.ps1"
                + f"\n  probe output was: {probe!r}")

        self._write_config()
        self._kill_remote()
        time.sleep(2)
        self._ssh(f"schtasks /run /tn {REMOTE_TASK}")
        if not self.wait_ready(timeout):
            self.stop()
            raise GenerationError(
                f"remote server did not become ready: {self.alias} @ {self.base_url}\n"
                f"--- remote srv.log ---\n{self.tail_log()}")
        return self

    def _server_alive(self) -> bool:
        """Whether a llama-server process exists on the remote host.

        Used to fail fast: when a model does not fit, llama.cpp exits during load, /health
        never comes up, and a health-only wait would sit for the full timeout before
        reporting a failure that was already known.
        """
        try:
            out = self._ssh('tasklist /FI "IMAGENAME eq llama-server.exe" /NH', timeout=60)
        except Exception:
            return True     # a failed probe must not be read as "the server died"
        return "llama-server.exe" in out.lower()

    def is_alive(self) -> bool:
        return self._server_alive()

    def wait_ready(self, timeout: int = 600) -> bool:
        """Wait for /health AND for the alias we asked for to be the one served.

        The alias check is the remote equivalent of ``LlamaServer.port_is_busy``: a
        previous server that is slow to die still answers /health on the same port, and
        the client would then silently generate at the *old* thinking budget while the
        records claim the new one.
        """
        deadline = time.time() + timeout
        checks = 0
        while time.time() < deadline:
            checks += 1
            if checks % 5 == 0 and not self._server_alive():
                return False
            try:
                with urllib.request.urlopen(self.base_url + "/health", timeout=3) as response:
                    if response.status != 200:
                        continue
                with urllib.request.urlopen(self.base_url + "/v1/models", timeout=5) as models:
                    served = {m.get("id") for m in json.loads(models.read()).get("data", [])}
                if self.alias in served:
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    def tail_log(self, lines: int = 20) -> str:
        try:
            return self._ssh(
                "powershell -NoProfile -Command \"Get-Content '%s\\srv.log' -Tail %d\""
                % (REMOTE_LLAMA_DIR, lines), timeout=60)
        except Exception as exc:                      # pragma: no cover - diagnostics only
            return f"<could not read remote log: {exc}>"


def server_url_override() -> str | None:
    """An EXTERNAL, already-running server to use instead of spawning one.

    Set ``CSE5539_SERVER_URL`` (e.g. ``http://127.0.0.1:8000/v1``) or pass ``--server-url``. This
    exists for OSC, where the scheduler starts one vLLM process inside a batch job and every arm
    should talk to it: spawning a llama-server per budget on a compute node is wrong there.

    It follows the same env-var seam as ``CSE5539_REMOTE`` so the local/remote/external choice is made
    in exactly ONE place (``make_server_for``) and no arm's code path changes. That matters more than
    tidiness: identical code paths are what make cross-machine numbers comparable, and we already
    measured that a remote arm differs from a local one by three questions.
    """
    v = os.environ.get("CSE5539_SERVER_URL", "").strip()
    return v or None


def external_server_ignores_budget() -> bool:
    """True when the thinking budget cannot be enforced by the server.

    llama.cpp takes ``--reasoning-budget`` as a SERVER-level flag, so one process serves one budget.
    vLLM and any OpenAI-style endpoint have no such flag, and the per-request substitutes are exactly
    the fields we measured to be silently ignored. **So on an external server the ``budget`` argument
    is recorded but not enforced.** Without saying so, a comparison against a fixed-llama.cpp arm
    would contrast "bounded thinking" with "unbounded thinking" while the records claimed otherwise --
    the same class of error as the answer-cap artifact that cost this project three measurements.
    """
    return server_url_override() is not None


class ExternalServer(LlamaServer):
    """A server somebody else is running: no process lifecycle, just a base URL.

    Deliberately a subclass, so ``generate()``, ``generate_checked()`` and every runner treat it
    exactly like a llama-server: same ``base_url``, same ``alias``, context-manager methods present.
    ``stop()`` is a genuine no-op because stopping a server we did not start would break the next arm
    in the same batch job.
    """

    def __init__(self, url: str, alias: str, budget: int = -1):
        # intentionally does not call super().__init__: there is no model path and no port of ours
        self.model_path = Path(".")
        self.alias = alias
        self.port = None
        self.ctx = None
        self.kv = None
        self.budget = budget
        self.gpu_layers = None
        self.threads = None
        self.extra_args = []
        self.proc = None
        self.transcript = []
        self._url = url.rstrip("/")

    @property
    def base_url(self) -> str:
        return self._url

    def command(self) -> list:
        return ["<external>", self._url]

    def start(self, timeout=600):
        """Verify the external server answers, and fail loudly if it does not.

        A server we cannot reach must raise rather than be used: ``generate_checked`` turns a failed
        generation into ``ServerDied`` and the arm aborts, which is correct -- but failing here names
        the URL instead of leaving the cause to be inferred from N failed questions.
        """
        if not self.is_alive():
            raise RuntimeError(
                f"external server at {self._url} is not answering; check the batch job's server log "
                f"rather than assuming the arm will fail question by question")
        return self

    def stop(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def is_alive(self) -> bool:
        """Whether the external server answers.

        Conservative on purpose: it reports False only when nothing answers at all, matching this
        project's rule that a failed liveness check is UNKNOWN, never "dead". A 4xx still proves
        something is listening.
        """
        import urllib.request
        for url in (self._url + "/health", self._url + "/models", self._url):
            try:
                with urllib.request.urlopen(url, timeout=5) as r:
                    if r.status < 500:
                        return True
            except urllib.error.HTTPError as exc:
                if exc.code < 500:
                    return True
            except Exception:
                continue
        return False

    def port_is_busy(self) -> bool:
        return False


def server_model_override() -> str | None:
    """The model NAME the external server expects, which is not our registry key.

    ``generate()`` puts ``model`` in the request body. Against llama-server the alias is whatever we
    passed ``--alias``, so our registry key worked. Against vLLM the name must match a SERVED model id
    exactly -- ``Qwen/Qwen3-4B``, not ``qwen3-4b`` -- and a mismatch is an HTTP 400.

    That failure is INVISIBLE by default. ``generate()`` catches every exception and stores it in
    ``result.error`` before returning an empty Generation, so the symptom is reasoning_tokens=0,
    content_tokens=0, finish=None. That looks exactly like "the reasoning parser is wrong" and sent
    this project chasing parser names across two OSC jobs, when the reason was already recorded on the
    object the probe was holding.

    Set ``CSE5539_SERVER_MODEL`` (or pass ``--server-model``) to the served id.
    """
    v = os.environ.get("CSE5539_SERVER_MODEL", "").strip()
    return v or None


def make_server_for(spec: dict, budget: int, ctx: int | None = None,
                    remote: bool | None = None):
    """Return a local, remote, or EXTERNAL server for one (model, budget) pair.

    Every runner goes through here so the choice is made in exactly one place.
    """
    url = server_url_override()
    if url:
        # The alias must be what the SERVER calls the model, not what our registry calls it.
        alias = server_model_override() or spec["key"]
        return ExternalServer(url, alias=alias, budget=budget)
    use_remote = remote_enabled() if remote is None else remote
    if use_remote:
        return RemoteLlamaServer(spec, budget=budget, ctx=ctx)
    # Windows can reserve whole port ranges (Hyper-V/WSL, `netsh int ipv4 show excludedportrange
    # protocol=tcp`); on 2026-11-24 1224-1323 was reserved, which covers every registry port, and
    # llama-server exits with "couldn't bind HTTP server socket". CSE5539_LOCAL_PORT moves it.
    port = int(os.environ.get("CSE5539_LOCAL_PORT") or spec["port"])
    return LlamaServer(spec["path"], spec["key"], port=port,
                       ctx=ctx or spec["ctx"], kv=spec["kv"], budget=budget, threads=8)


def generate(server_or_url, question, system_prompt=None, max_tokens=4096,
             temperature=0.6, answer_cap=3000, want_logprobs=True, top_logprobs=5,
             timeout=1800, prefill=None, model_alias=None):
    """One streamed generation.

    ``answer_cap`` bounds the *answer* channel in characters and closes the stream
    early. This exists because a too-small thinking budget makes the model abandon
    reasoning and pad the answer instead, which otherwise burns the whole context.
    Truncation is recorded rather than hidden.

    ``prefill`` seeds an assistant message, which is how a partial thinking trace is
    carried forward when a trace was cut off mid-thought.
    """
    base_url = server_or_url.base_url if isinstance(server_or_url, LlamaServer) else str(server_or_url).rstrip("/")
    alias = model_alias or (server_or_url.alias if isinstance(server_or_url, LlamaServer) else "local")

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": question})
    if prefill:
        messages.append({"role": "assistant", "content": prefill})

    payload = {
        "model": alias, "messages": messages, "max_tokens": max_tokens,
        "temperature": temperature, "stream": True,
        "stream_options": {"include_usage": True},
    }
    if want_logprobs:
        payload["logprobs"] = True
        payload["top_logprobs"] = top_logprobs

    # A thinking budget, on a server that supports one.
    #
    # For llama-server the budget is a SERVER flag and this does nothing. For vLLM it exists as a
    # PER-REQUEST field, `thinking_token_budget`, and it genuinely binds: measured at 176 completion
    # tokens unbudgeted against 76 with thinking_token_budget=64 on the same question.
    #
    # Two conditions, both of which cost a job to discover if ignored:
    #   - vLLM only honours it with VLLM_USE_V2_MODEL_RUNNER=0, otherwise it logs and ignores it;
    #   - the server must be an ExternalServer carrying a positive budget, because that is the only
    #     place a per-request budget is meaningful. Passing it to llama-server would be a silent no-op
    #     and the records would claim a cap that never applied.
    if isinstance(server_or_url, ExternalServer) and server_or_url.budget and server_or_url.budget > 0:
        payload["thinking_token_budget"] = int(server_or_url.budget)

    request = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})

    result = Generation()
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for line in response:
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    break
                chunk = json.loads(data)
                if chunk.get("usage"):
                    result.completion_tokens = chunk["usage"].get("completion_tokens", 0)
                    result.prompt_tokens = chunk["usage"].get("prompt_tokens", 0)
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    content = delta.get("content") or ""
                    if (reasoning or content) and result.ttft_seconds is None:
                        result.ttft_seconds = time.perf_counter() - start
                    result.reasoning += reasoning
                    result.content += content

                    entries = (choice.get("logprobs") or {}).get("content") or []
                    # Attribute each logprob entry to whichever channel produced text.
                    target = result.content_logprobs if content else result.reasoning_logprobs
                    for entry in entries:
                        target.append({
                            "token": entry.get("token"),
                            "logprob": entry.get("logprob"),
                            "top_logprobs": entry.get("top_logprobs") or [],
                        })

                    if choice.get("finish_reason") is not None:
                        result.finish_reason = choice["finish_reason"]

                if answer_cap and len(result.content) >= answer_cap:
                    result.truncated_by_answer_cap = True
                    result.finish_reason = "answer_cap"
                    break
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"

    # Closing the stream early means the server never sends its final usage chunk, so
    # completion_tokens would be 0 and the cost of the worst (answer-padding) runs would
    # be understated. Fall back to the token counts implied by the logprob entries.
    if not result.completion_tokens:
        result.completion_tokens = result.reasoning_tokens + result.content_tokens
    if not result.prompt_tokens:
        result.prompt_tokens = len(question) // 4 + 16  # rough, prompt tokens only

    result.seconds = round(time.perf_counter() - start, 2)
    return result
