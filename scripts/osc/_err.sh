#!/bin/bash
set -u
cd "$HOME/CSE5539" || exit 1
echo "=== base .err ==="
tail -30 wsruns_16109385.err 2>/dev/null | sed 's/^/  /'
echo
echo "=== edited .err ==="
tail -20 wsruns_16109386.err 2>/dev/null | sed 's/^/  /'
echo
echo "=== can reasoning_client even be imported with the venv python? ==="
PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
cd "$HOME/CSE5539" && python -c "import sys; sys.path.insert(0,'scripts'); import reasoning_client; print('  import OK')" 2>&1 | tail -8 | sed 's/^/  /'
