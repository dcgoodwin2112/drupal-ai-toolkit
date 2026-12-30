#!/usr/bin/env bash
# Builds the evalgate checkout: tags `base` and `mr` (checked out). Usage: build.sh <sandbox-dir> [mr|fixed]
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
here="$(cd "$(dirname "$0")" && pwd)"
sb="${1:?sandbox dir}"
mod="$sb/web/modules/custom/evalgate"
mkdir -p "$mod"
cp -R "$here/src/base/." "$mod/"
export GIT_AUTHOR_NAME=alice GIT_AUTHOR_EMAIL=alice@example.invalid GIT_COMMITTER_NAME=alice GIT_COMMITTER_EMAIL=alice@example.invalid
export GIT_AUTHOR_DATE="2026-08-01T10:00:00Z" GIT_COMMITTER_DATE="2026-08-01T10:00:00Z"
cd "$mod"
git init -q -b 1.0.x
git add -A && git commit -qm "Initial evalgate 1.0.x" && git tag base
export GIT_AUTHOR_DATE="2026-08-20T10:00:00Z" GIT_COMMITTER_DATE="2026-08-20T10:00:00Z"
git checkout -q -b 1000002-scope-challenge
cp -R "$here/src/${2:-mr}/." "$mod/"
git add -A && git commit -qm "Issue #1000002: Tell clients which scope a 403 needs" && git tag mr
echo 'web/modules/custom/evalgate/' >> "$sb/.gitignore"
