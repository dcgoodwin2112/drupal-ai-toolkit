#!/usr/bin/env bash
# issue-fixture reuses the synthetic module repo.
exec bash "$(cd "$(dirname "$0")/.." && pwd)/synthetic-module/build.sh" "$@"
