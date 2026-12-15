#!/usr/bin/env python3
"""Pull OSC result directories back into the local results/ tree.

WHY THIS IS NEEDED SEPARATELY. The arms run on Cardinal and write to ~/CSE5539/results there. Every
analysis script here -- saturation.py, run_index.py, the six verifiers -- reads ROOT/results locally,
so results that stay on the cluster are results this repository cannot see. Nothing about running on
OSC removes the need for the results to end up where the tooling looks.

The transport is tar+pscp rather than rsync/scp because PuTTY's pscp is the only client on this box
that can take a password without a terminal (OSC enforces a second factor after public-key auth, so a
key alone does not authenticate). A tarball also keeps it to one transfer.

    python -u scripts/fetch_osc_results.py --list
    python -u scripts/fetch_osc_results.py --pull osc-20261028
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "cardinal-login01.hpc.osc.edu"
USER = "tacoin"
FINGERPRINT = "SHA256:AQ/cDcms8EPV3bd9x8w2SVrl6sJMDSdITBEbNCQ5w+A"
PW_FILE = Path.home() / ".ssh" / "osc_pw.txt"
PLINK = r"C:\Program Files\PuTTY\plink.exe"
PSCP = r"C:\Program Files\PuTTY\pscp.exe"

BANNER_SKIP = ("This system is for", "monitored", "authorized users", "computer system without",
               "course of monitoring", "system personnel", "activities of authorized",
               "expressly consents", "reveals possible", "law enforcement", "****")


def password() -> str:
    if not PW_FILE.exists():
        raise SystemExit(f"missing OSC password file: {PW_FILE}")
    return PW_FILE.read_text(encoding="ascii").strip()


def remote(command: str) -> str:
    out = subprocess.run([PLINK, "-ssh", "-batch", "-hostkey", FINGERPRINT,
                          "-l", USER, "-pw", password(), HOST, command],
                         capture_output=True, text=True, timeout=600)
    lines = [l for l in (out.stdout or "").splitlines()
             if not any(b in l for b in BANNER_SKIP) and l.strip()]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--pull", metavar="PREFIX")
    a = ap.parse_args()

    if a.list:
        print("result directories on Cardinal:")
        print(remote("ls -d ~/CSE5539/results/osc-* 2>/dev/null | xargs -r -n1 basename"))
        return 0

    if not a.pull:
        ap.error("give --list or --pull PREFIX")

    remote_dirs = remote(f"ls -d ~/CSE5539/results/{a.pull}* 2>/dev/null").splitlines()
    remote_dirs = [d.strip() for d in remote_dirs if d.strip()]
    if not remote_dirs:
        print(f"nothing on the cluster matches results/{a.pull}*")
        return 1
    print(f"found {len(remote_dirs)} director{'y' if len(remote_dirs) == 1 else 'ies'}:")
    for d in remote_dirs:
        print(f"  {Path(d).name}")

    with tempfile.TemporaryDirectory() as td:
        tarball = Path(td) / "osc_results.tar.gz"
        names = " ".join(f"results/{Path(d).name}" for d in remote_dirs)
        print("\npacking on the cluster...")
        packed = remote(f"cd ~/CSE5539 && tar -czf /tmp/osc_pull.tar.gz {names} && "
                        f"ls -lh /tmp/osc_pull.tar.gz | awk '{{print $5}}'")
        print(f"  archive size: {packed}")

        print("downloading...")
        r = subprocess.run([PSCP, "-batch", "-hostkey", FINGERPRINT, "-pw", password(),
                            f"{USER}@{HOST}:/tmp/osc_pull.tar.gz", str(tarball)],
                           capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            print("  download FAILED")
            print("  " + (r.stderr or r.stdout or "").strip()[:400])
            return 2
        print(f"  got {tarball.stat().st_size / 1e6:.1f} MB")

        print("extracting into the local results/ tree...")
        subprocess.run(["tar.exe", "-xzf", str(tarball), "-C", str(ROOT)], check=True)
        remote("rm -f /tmp/osc_pull.tar.gz")

    # Verify the records are readable, because a corrupt transfer parses as an empty arm.
    import json
    total = 0
    for d in remote_dirs:
        folder = ROOT / "results" / Path(d).name
        gp = folder / "generations.jsonl"
        if not gp.exists():
            print(f"  {folder.name}: NO generations.jsonl")
            continue
        rows, bad = 0, 0
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                json.loads(line)
                rows += 1
            except json.JSONDecodeError:
                bad += 1
        total += rows
        summary = "yes" if (folder / "summary.json").exists() else "NO"
        print(f"  {folder.name}: {rows} rows, {bad} unparseable, summary.json {summary}")
    print(f"\n{total} records now in {ROOT / 'results'}")
    print("next: python -u scripts/saturation.py   (it reads results/ directly)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
