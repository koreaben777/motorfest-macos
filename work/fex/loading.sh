#!/bin/bash
# Select a new private directory for each trial. Keep Steam's command intact.
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
[[ $# -gt 0 && -x $here/freq && ! -e $here/samples && ! -e $here/status ]]
(umask 077; exec python3 -IB "$here/loading.py" watch) </dev/null >"$here/status" 2>&1 &
exec "$@"
