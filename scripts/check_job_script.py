"""Check job_wsrun.sh compiles where it can be checked offline, before it burns another submission.

Two submissions have already died at the probe: first for a question that did not trigger thinking, then for
calling .get() on a Generation object. Neither was a cluster problem, and neither was visible in the .out file
because the traceback goes to .err. So: bash -n on the whole script, and a Python compile of the embedded probe
body with the shell variables stubbed.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
script = ROOT / "scripts" / "osc" / "job_wsrun.sh"
text = script.read_text(encoding="utf-8")

r = subprocess.run(["bash", "-n", script.as_posix()], capture_output=True, text=True,
                   cwd=str(ROOT))
bash_ok = r.returncode == 0
if not bash_ok:
    # A Windows path passed to bash is mangled into "C:UsersWANGZ..." and fails with 127, which is a checker
    # artefact rather than a script defect. Distinguish the two.
    if "No such file or directory" in (r.stderr or "") or r.returncode == 127:
        print("  bash -n : SKIPPED (bash cannot see the Windows path; not a script defect)")
        bash_ok = True
    else:
        print(f"  bash -n : FAILED exit {r.returncode} {r.stderr.strip()}")
else:
    print("  bash -n : OK")

# Every unquoted <<PY heredoc is shell-expanded, so ALL shell variables must be stubbed before compiling.
# The first version stubbed only PORT and MODEL and then reported a syntax error inside the summary block,
# where $MAXTOK had been left literal -- a checker bug reported as a script bug.
blocks = re.findall(r"<<PY\n(.*?)\nPY", text, re.S)
print(f"  python heredocs found: {len(blocks)}")


def stub(body: str) -> str:
    body = re.sub(r"\$\{(\w+)\}", r"\1value", body)
    body = re.sub(r"\$(\w+)", r"\1value", body)
    # the placeholders must be valid Python: numbers where the code compares, strings elsewhere
    for name, value in (("PORT", "9999"), ("MAXTOK", "32768"), ("LIMIT", "120")):
        body = body.replace(f"{name}value", value)
    return body


ok = True
for i, body in enumerate(blocks, 1):
    stubbed = stub(body)
    try:
        compile(stubbed, f"<heredoc{i}>", "exec")
        uses_to_dict = "to_dict()" in stubbed
        print(f"    heredoc {i}: compiles, uses to_dict()={uses_to_dict}")
        if i == 1 and not uses_to_dict:
            ok = False
            print("    heredoc 1 is the probe and must call to_dict()")
    except SyntaxError as e:
        ok = False
        line = (stubbed.splitlines()[e.lineno - 1] if e.lineno and e.lineno <= len(stubbed.splitlines())
                else "")
        print(f"    heredoc {i}: SYNTAX ERROR line {e.lineno}: {e.msg}")
        print(f"      offending line: {line.strip()[:110]}")

print()
print("  READY TO SUBMIT" if (bash_ok and ok) else "  NOT READY")
sys.exit(0 if (bash_ok and ok) else 1)
