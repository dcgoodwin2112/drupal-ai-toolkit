#!/usr/bin/env bash
# The current sprint from the ledger dates, and open-issue totals for it and the next two at group scope (x-total), in one call.
#   sprint.sh [--baseline <NN>] [--span 3] [--json]   → current <N> label=<year>Sprint<N> start=<date> end=<date> basis=ledger|counted|labels|none
#                                                       sprint <N> group=<total> label=<year>Sprint<N>   (from <NN>; default: the current sprint)
#   sprint.sh --labels <NN>                          → issues/label/project rows: lane + state label counts and open issues per project (every page)
exec python3 "$(dirname "$0")/contrib.py" sprint "$@"
