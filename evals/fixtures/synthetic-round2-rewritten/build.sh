#!/usr/bin/env bash
# Round-2 scenario (rewritten); see ../synthetic-module/build-round2.sh.
exec bash "$(cd "$(dirname "$0")" && pwd)/../synthetic-module/build-round2.sh" "$1" rewritten
