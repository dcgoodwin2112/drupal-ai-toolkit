#!/usr/bin/env bash
# Rewrite generated blocks in the sprint ledgers (facts, weekly), pre-initiative MR list, and history.md.
#   refresh.sh [LEDGER ...]   (default: newest two ledgers)
exec python3 "$(dirname "$0")/contrib.py" refresh "$@"
