#!/usr/bin/env bash
# Cold read of one merge request in an isolated export. See coldread.py --help.
exec python3 "$(dirname "$0")/coldread.py" "$@"
