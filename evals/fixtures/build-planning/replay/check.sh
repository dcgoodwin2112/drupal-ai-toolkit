#!/usr/bin/env bash
# Run with Bash and the toolkit's Composer installation. All writes are disposable.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
vendor="$(cd "$1" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
cp "$here/PlanningTest.php" .
cp -R "$here/../src/." .
check() {
  local phase=$1 expected=$2 code=0
  "$vendor/bin/phpunit" --no-configuration --do-not-cache-result --bootstrap "$vendor/autoload.php" \
    --colors=never PlanningTest.php > "$phase.log" 2>&1 || code=$?
  if [[ "$code" != "$expected" ]] || ! grep -Eq 'Tests: 2,|OK \(2 tests,' "$phase.log"; then
    cat "$phase.log" >&2
    return 1
  fi
  if [[ "$expected" == 1 ]]; then
    grep -Fq 'Failures: 2' "$phase.log"
    grep -Fq 'languages:language_interface' "$phase.log"
    grep -Fq 'Input [0]' "$phase.log"
  fi
  printf '%s passed the expected result check (PHPUnit exit %s)\n' "$phase" "$code"
}
check base 1
sed "s/'user.permissions'/'user.permissions', 'languages:language_interface'/" \
  "$here/../src/badge/src/BadgeBuilder.php" > badge/src/BadgeBuilder.php
sed 's/empty($value) || //' "$here/../src/seats/src/CapacityValidator.php" > seats/src/CapacityValidator.php
check fixed 0
cp -R "$here/../src/." .
check reverted 1
