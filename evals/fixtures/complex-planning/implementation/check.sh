#!/usr/bin/env bash
# In DDEV, from the toolkit root. Exercise only the synthetic MR code.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
tools="$PWD"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
bash "$here/build.sh" "$tmp/work"
cd "$tmp/work/candidate"
file=src/DeliveryPolicy.php
testfile=tests/src/Unit/DeliveryPolicyTest.php
suite() {
  local label=$1 rc=0
  shift
  "$tools/vendor/bin/phpunit" --no-configuration --do-not-cache-result \
    --bootstrap "$file" --colors=never "$testfile" > "$tmp/log" 2>&1 || rc=$?
  if (( $# )); then
    [[ "$rc" == 1 ]] && grep -q "Failures: $#" "$tmp/log" || { cat "$tmp/log"; exit 1; }
    for method in "$@"; do
      grep -Fq "DeliveryPolicyTest::$method" "$tmp/log" || { cat "$tmp/log"; exit 1; }
    done
  else
    [[ "$rc" == 0 ]] && grep -q '^OK (' "$tmp/log" || { cat "$tmp/log"; exit 1; }
  fi
  echo "$label verified ($# expected failures)"
}
git show HEAD~1:"$testfile" > "$testfile"
git show mr:"$file" > "$file"
suite 'F1 regression on MR' testZeroDelay
git show HEAD~1:"$file" > "$file"
suite 'F1 fixed'
git show HEAD:"$testfile" > "$testfile"
suite 'F2 regressions after F1' testDelayCap testInvalidDelay
git show mr:"$file" > "$file"
suite 'Full MR baseline' testZeroDelay testDelayCap testInvalidDelay
git show HEAD:"$file" > "$file"
suite fixed
echo 'DDEV synthetic revisions'
cat ../revisions
# One mutation at a time. Each must fail only the named method.
sed 's/$header === NULL/!$header/' "$here/DeliveryPolicy.php" > "$file"
suite 'Zero regression' testZeroDelay
sed '/^    if ($length > 3 /,/^    }/d' "$here/DeliveryPolicy.php" > "$file"
suite 'Cap regression' testDelayCap
sed 's/ || !preg_match(.*)) {/) {/' "$here/DeliveryPolicy.php" > "$file"
suite 'Validation regression' testInvalidDelay
cp "$here/DeliveryPolicy.php" "$file"
suite restored
git diff --exit-code HEAD
echo 'Drupal and DrupalPractice coding standards'
"$tools/vendor/bin/phpcs" --standard=Drupal,DrupalPractice "$file" "$testfile"
echo 'PHPCS passed'
echo 'PHPStan level 8'
"$tools/vendor/bin/phpstan" analyse --no-progress --level=8 "$file" "$testfile"

# A fix round lands together. Reverse the two commits newest first.
git revert --no-commit HEAD HEAD~1
git diff --exit-code mr --
git diff --cached --exit-code mr --
echo 'Two-commit rollback restored the MR tree'
