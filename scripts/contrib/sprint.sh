#!/usr/bin/env bash
# Sprint probes in one call: open-issue totals for sprints NN, NN+1, NN+2 at group scope and on project ai (x-total).
#   sprint.sh --baseline <NN> [--span 3] [--json]     → sprint <N> group=<total> ai=<total> label=<year>Sprint<N>
#   sprint.sh --labels <NN>                          → issues/label/project rows: lane + state label counts and open issues per project (every page)
exec python3 "$(dirname "$0")/contrib.py" sprint "$@"
