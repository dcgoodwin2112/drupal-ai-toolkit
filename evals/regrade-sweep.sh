#!/usr/bin/env bash
# Regrade every results dir behind baselines/<provider>.json with the current graders; exit 1 on any verdict flip.
#   regrade-sweep.sh [provider]
exec python3 "$(dirname "$0")/regrade_sweep.py" "$@"
