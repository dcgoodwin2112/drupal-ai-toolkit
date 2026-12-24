#!/usr/bin/env bash
# Sprint hours per local day as a markdown table, from the ledger; each entry lands on the day its note was posted (needs glab auth for note times).
#   hours.sh [--offline] [--sprint <NN>] [--tz America/New_York]     (default: newest ledger, EST/EDT)
exec python3 "$(dirname "$0")/contrib.py" hours "$@"
