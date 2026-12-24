#!/usr/bin/env bash
# Our notes on issues/MRs (id, time, body), many refs in one call. Honors DRUPALCODE_API and CONTRIB_GLAB=0 (evals).
#   notes.sh ai#9100003 ai_agents#9100001 ai_context!71002 [--all]      (legacy: notes.sh <project> <iid>)
exec python3 "$(dirname "$0")/contrib.py" notes "$@"
