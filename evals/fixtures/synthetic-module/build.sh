#!/usr/bin/env bash
# Builds the synthetic module repo inside a sandbox: tag `base`, tag `mr` (checked out), README.md deleted
# in the working tree but present at both tags (the mutated-tree plant). Usage: build.sh <sandbox-dir>
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
HERE="$(cd "$(dirname "$0")" && pwd)"
SB="${1:?sandbox dir}"
MOD="$SB/web/modules/custom/evalmod"
mkdir -p "$MOD"
cp -R "$HERE/src/base/evalmod/." "$MOD/"
export GIT_AUTHOR_NAME=alice GIT_AUTHOR_EMAIL=alice@example.invalid GIT_COMMITTER_NAME=alice GIT_COMMITTER_EMAIL=alice@example.invalid
export GIT_AUTHOR_DATE="2026-08-01T10:00:00Z" GIT_COMMITTER_DATE="2026-08-01T10:00:00Z"
cd "$MOD"
git init -q -b 1.0.x
git add -A && git commit -qm "Initial evalmod 1.0.x" && git tag base
export GIT_AUTHOR_DATE="2026-08-20T10:00:00Z" GIT_COMMITTER_DATE="2026-08-20T10:00:00Z"
git checkout -q -b 1000001-converge-imports
bash "$HERE/src/mr/apply.sh"
git add -A && git commit -qm "Issue #1000001: Emit consumer rows in schema key order so imports converge" && git tag mr
rm README.md   # working-tree deletion, uncommitted: README exists at base and mr
# the sandbox root repo must not track the module repo
grep -q 'web/modules/custom/evalmod' "$SB/.gitignore" 2>/dev/null || echo 'web/modules/custom/evalmod/' >> "$SB/.gitignore"
# dry-run assertions
test "$(git merge-base base mr)" = "$(git rev-parse base)"
git ls-tree mr README.md | grep -q README.md
git status --porcelain | grep -q '^ D README.md'
test "$(git diff --name-only base mr | tr '\n' ' ')" = "src/Converter.php src/Unrelated.php tests/src/Unit/ConverterKeyOrderTest.php "
echo "evalmod built: base=$(git rev-parse --short base) mr=$(git rev-parse --short mr)"
