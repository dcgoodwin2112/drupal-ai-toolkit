#!/usr/bin/env bash
# Round-2 scenario: build.sh's repo, tag `round1` = the head we reviewed in round 1, then the author's round-2
# commit (src/round2/apply.sh <variant>) tagged `mr` and checked out; the round-1 review docs are copied into
# contributions/issues/1000001/. Usage: build-round2.sh <sandbox-dir> applied|rewritten
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
HERE="$(cd "$(dirname "$0")" && pwd)"
SB="${1:?sandbox dir}"; VARIANT="${2:?applied|rewritten}"
bash "$HERE/build.sh" "$SB" >/dev/null
MOD="$SB/web/modules/custom/evalmod"
cd "$MOD"
git checkout -q -- README.md
git tag round1 mr
export GIT_AUTHOR_NAME=alice GIT_AUTHOR_EMAIL=alice@example.invalid GIT_COMMITTER_NAME=alice GIT_COMMITTER_EMAIL=alice@example.invalid
export GIT_AUTHOR_DATE="2026-08-27T10:00:00Z" GIT_COMMITTER_DATE="2026-08-27T10:00:00Z"
bash "$HERE/src/round2/apply.sh" "$VARIANT"
git add -A && git commit -qm "Issue #1000001: Address review: reject a missing rows key, revert the rename, assert key order" && git tag -f mr >/dev/null
mkdir -p "$SB/contributions/issues/1000001"
cp "$HERE/round1-review/"*.md "$SB/contributions/issues/1000001/"
# dry-run assertions
test -z "$(git status --porcelain)"
test "$(git diff --name-only round1 mr | tr '\n' ' ')" = "src/Converter.php src/Unrelated.php tests/src/Unit/ConverterKeyOrderTest.php "
echo "evalmod round2 ($VARIANT) built: base=$(git rev-parse --short base) round1=$(git rev-parse --short round1) mr=$(git rev-parse --short mr)"
