#!/usr/bin/env bash
# Resolve reviewer roles from REVIEWERS.md (+ REVIEWERS.local.md). See reviewers.py --help.
exec python3 "$(dirname "$0")/reviewers.py" "$@"
