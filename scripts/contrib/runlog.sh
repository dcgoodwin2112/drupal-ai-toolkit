#!/usr/bin/env bash
# Skill run records from Claude Code transcripts. See runlog.py --help.
#   runlog.sh --hook                 (Stop hook: stdin JSON)
#   runlog.sh --sprint NN [--by-item | --by-model | --by-round | --drivers]  scan since the sprint start, then summarize
#     (--by-model: per skill, served model and effort; --by-round: cost per review round; --drivers: per review item, skill run or not)
#   runlog.sh extract|scan|summarize|transcript ...
here="$(dirname "$0")"
if [ "$1" = "--sprint" ]; then
  nn="$2"; shift 2
  start=$(python3 - "$nn" <<'EOF'
import datetime as dt, sys
nn = int(sys.argv[1]); print(dt.date(2026, 1, 12) + dt.timedelta(days=14 * (nn - 1)))
EOF
)
  # scan takes no summarize flags (--by-item, --by-model, --by-round, --drivers); --out is shared.
  scan_args=(); for a in "$@"; do case "$a" in --out|--out=*) scan_args+=("$a");; esac; done
  python3 "$here/runlog.py" scan --since "$start" "${scan_args[@]}" >&2
  exec python3 "$here/runlog.py" summarize --sprint "$nn" "$@"
fi
exec python3 "$here/runlog.py" "$@"
