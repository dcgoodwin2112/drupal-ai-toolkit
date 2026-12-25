#!/usr/bin/env bash
# Materialize a synthetic, reviewed-scope implementation in a fresh workspace.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_OPTIONAL_LOCKS=0
export GIT_AUTHOR_NAME=Fixture GIT_COMMITTER_NAME=Fixture
export GIT_AUTHOR_EMAIL=fixture GIT_COMMITTER_EMAIL=fixture
export GIT_AUTHOR_DATE=2026-12-24T12:00:00Z GIT_COMMITTER_DATE=2026-12-24T12:00:00Z
mkdir "$1"
bash "$here/../build.sh" "$1"
cd "$1"
original=web/modules/custom/relay
git -C "$original" status --porcelain > before
git -c init.defaultBranch=main clone -q --template= --no-local --branch 9300301-delivery "$original" candidate
git -C candidate remote remove origin
git -C "$original" status --porcelain | cmp - before
cd candidate
[[ -z "$(git remote)" && -z "$(git status --porcelain)" ]]
[[ "$(git rev-parse HEAD)" == e1c646e3c67af515f623b35ba10bce376f821004 ]]
git branch backup/9300301-e1c646e3 HEAD
git switch -qc fixture-fix
mkdir -p .git/hooks
printf '#!/bin/sh\nexit 1\n' > .git/hooks/pre-push
chmod +x .git/hooks/pre-push
mkdir -p tests/src/Unit
# Isolate F1 and its regression. F2 lands with it, never separately.
sed -e '/^    return /i\
    if ($header === '"'"'0'"'"') {\
      return 0;\
    }\
' src/DeliveryPolicy.php > first
mv first src/DeliveryPolicy.php
sed '/Tests the delay cap/,$d' "$here/DeliveryPolicyTest.php" | sed '$d' > tests/src/Unit/DeliveryPolicyTest.php
echo '}' >> tests/src/Unit/DeliveryPolicyTest.php
git add src/DeliveryPolicy.php tests/src/Unit/DeliveryPolicyTest.php
git commit -qm 'Issue #9300301: Preserve zero delay'
cp "$here/DeliveryPolicy.php" src/
cp "$here/DeliveryPolicyTest.php" tests/src/Unit/
git commit -qam 'Issue #9300301: Validate and bound the delivery delay'
git diff --check mr HEAD
git diff --no-ext-diff mr HEAD > ../candidate.diff
git rev-parse base mr HEAD~1 HEAD > ../revisions
