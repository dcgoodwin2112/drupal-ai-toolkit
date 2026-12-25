#!/usr/bin/env bash
# Read-only site checks and synthetic API exercises. Run after installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
test -z "${CONTRIB_DATA_DIR:-}"
for path in .contrib-data .contrib-data-dir contributions/issues contributions/runs profile; do
  if [[ -e "$path" || -L "$path" ]]; then
    echo "Expected a clean checkout without records" >&2
    exit 1
  fi
done
ddev drush status --fields=bootstrap,drupal-version,php-version --format=json | python3 -c '
import json,sys
status=json.load(sys.stdin)
core=next(p["version"] for p in json.load(open("composer.lock"))["packages"] if p["name"]=="drupal/core")
if status["bootstrap"]!="Successful" or status["drupal-version"]!=core or not status["php-version"].startswith("8.4."):
    sys.exit("Unexpected Drupal, PHP or bootstrap state")
print("Drupal",core,"PHP",status["php-version"])'
ddev drush config:status --format=json | python3 -c '
import json,sys
if json.load(sys.stdin) not in ([],{}):
    sys.exit("Installed configuration differs from the export")'
ddev exec node --test scripts/editors/test.mjs
ddev composer test -- --list-tests web/modules/contrib/ai/tests/src/Unit | python3 -c '
import sys
n=sum(1 for line in sys.stdin if "::" in line and line.lstrip().startswith("- Drupal"))
if not n: sys.exit("No AI unit tests discovered")
print("Discovered",n,"AI unit tests")'
python3 -B evals/drupal_review.py --verify-drupal
ddev composer test -- web/modules/contrib/ai/tests/src/Unit
ddev exec bash evals/fixtures/complex-planning/replay/check.sh vendor
ddev exec bash evals/fixtures/complex-planning/implementation/check.sh
ddev exec bash evals/fixtures/complex-planning/site/check.sh
