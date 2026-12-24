#!/usr/bin/env bash
# Unlogged GitLab activity vs contributions/ ledgers. See contributions/README.md.
#   harvest.sh [--since DATE] [--count | --hook | --json]
exec python3 "$(dirname "$0")/contrib.py" harvest "$@"
