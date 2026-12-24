#!/usr/bin/env bash
# Keep the existing Claude and Codex hook command and trust entry stable.
exec python3 -I "$(dirname "$0")/push_gate.py"
