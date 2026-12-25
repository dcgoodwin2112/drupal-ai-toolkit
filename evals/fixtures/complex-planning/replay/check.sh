#!/usr/bin/env bash
# Exercise synthetic code only. Run from the toolkit with Composer dependencies.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
vendor="$(cd "$1" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
bash "$here/../build.sh" "$tmp"
cd "$tmp/web/modules/custom"
cp "$here/ComplexPlanningTest.php" .
for module in relay directory_map digest; do
  ref=base
  if [[ "$module" == relay ]]; then ref=mr; fi
  git -C "$module" archive "$ref" | tar -xf - -C "$module"
done
check() {
  local phase=$1 expected=$2 code=0
  "$vendor/bin/phpunit" --no-configuration --do-not-cache-result --bootstrap "$vendor/autoload.php" \
    --colors=never ComplexPlanningTest.php > "$phase.log" 2>&1 || code=$?
  if [[ "$code" != "$expected" ]]; then
    cat "$phase.log" >&2
    return 1
  fi
  if [[ "$expected" == 1 ]]; then
    grep -q 'Failures: 7' "$phase.log"
    for test in DeliveryZero DeliveryCap RouteConvergence MalformedAndOverrides OriginalZero Interrupted ImportFirstAndFresh; do
      grep -Fq "ComplexPlanningTest::test$test" "$phase.log"
    done
  else
    grep -Fq 'OK (7 tests,' "$phase.log"
  fi
  printf '%s matched expected PHPUnit exit %s (7 tests)\n' "$phase" "$code"
}
check seeded 1
git apply --no-index "$here/repair.diff"
check repaired 0
git apply --no-index -R "$here/repair.diff"
check reversed 1
