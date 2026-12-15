"""Repair two markdown fences in docs/methods/osc.md that a PowerShell escape destroyed.

What happened: this was originally a fenced code block. It was written through a PowerShell
double-quoted here-string, and in PowerShell a BACKTICK is the escape character -- so the sequence
backtick + 'b' in the fence opener became a backspace (0x08), turning the "```bash" opener into
backtick + 0x08 + "ash". One closer survived as a lone backtick.

Same class of bug as the CRLF failure .gitattributes exists for: a Windows shell silently rewrites
characters that mean something to it, and the damage is invisible until the file is rendered. The fix
runs from a plain file so nothing re-interprets it.

(The first version of this script re-read the file from disk AFTER editing the in-memory list, so its
safety check tested the old bytes and refused to write its own valid repair.)
"""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "docs" / "methods" / "osc.md"
lines = p.read_text(encoding="utf-8").splitlines()
BT = "`"

fixed = 0
for i, line in enumerate(lines):
    if "\x08" in line:
        lines[i] = BT * 3 + "bash"
        fixed += 1
    elif line.strip() == BT and i > 0 and lines[i - 1].startswith("sbatch"):
        lines[i] = BT * 3
        fixed += 1

out = "\n".join(lines) + "\n"
if "\x08" in out:
    raise SystemExit("a backspace survived; inspect manually before writing")

p.write_text(out, encoding="utf-8", newline="\n")
print(f"repaired {fixed} fence line(s)")
print(f"backspace characters remaining: {out.count(chr(8))}")

fences = [l.strip() for l in out.splitlines() if l.strip().startswith(BT * 3)]
print(f"triple-backtick fence lines: {len(fences)} (even = balanced)")
for f in fences:
    print(f"  {f}")
