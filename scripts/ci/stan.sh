#!/usr/bin/env bash
# phpstan with the same stack drupal.org GitLab CI uses (phpstan-drupal, deprecation rules, PHPUnit ext).
#   ddev composer stan -- <module> [extra phpstan args]
# Uses the module's own phpstan.neon(.dist); without one, a CI-like default (level 1, whole module).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
MOD="${1:?module name}"; shift || true
DIR="$ROOT/web/modules/contrib/$MOD"
[ -d "$DIR" ] || DIR="$ROOT/web/modules/custom/$MOD"
[ -d "$DIR" ] || { echo "no such module: $MOD" >&2; exit 2; }
cd "$DIR"
CONF=""
for c in phpstan.neon phpstan.neon.dist; do [ -f "$c" ] && { CONF="$c"; break; }; done
if [ -z "$CONF" ]; then
  CONF="$(mktemp -t phpstan-XXXX.neon)"
  # phpstan/extension-installer already loads phpstan-drupal and the deprecation
  # rules; including them again is a fatal "included multiple times" error in
  # phpstan 2 (zero files analysed, exit 1 with only the warning printed).
  INCLUDES=""
  if [ ! -d "$ROOT/vendor/phpstan/extension-installer" ]; then
    INCLUDES="includes:
  - $ROOT/vendor/mglaman/phpstan-drupal/extension.neon
  - $ROOT/vendor/phpstan/phpstan-deprecation-rules/rules.neon
"
  fi
  cat > "$CONF" <<NEON
${INCLUDES}parameters:
  level: 1
  paths: [ '$DIR' ]
  fileExtensions: [ php, module, inc, install, theme, profile ]
  excludePaths: [ '$DIR/node_modules (?)', '$DIR/vendor (?)' ]
  # drupal.org's gitlab_templates default and the ai_agents config ignore this rule: new static() is the Drupal DI pattern.
  ignoreErrors:
    - '#^Unsafe usage of new static#'
  reportUnmatchedIgnoredErrors: false
NEON
  echo "no phpstan.neon in $MOD — using CI-like default (level 1)" >&2
fi
exec "$ROOT/vendor/bin/phpstan" analyse -c "$CONF" --memory-limit=1G --no-progress "$@"
