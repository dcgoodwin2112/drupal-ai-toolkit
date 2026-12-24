#!/usr/bin/env bash
# cspell exactly as the drupal.org GitLab CI job runs it: gitlab_templates' default .cspell.json passed through
# its prepare-cspell.php (module name parts, _CSPELL_WORDS, _CSPELL_IGNORE_PATHS, core dictionaries), from the module root.
#   ddev composer spell -- <module> [extra cspell args]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/scripts/ci/cspell"
MOD="${1:?module name}"; shift || true
DIR="$ROOT/web/modules/contrib/$MOD"
[ -d "$DIR" ] || DIR="$ROOT/web/modules/custom/$MOD"
[ -d "$DIR" ] || { echo "no such module: $MOD" >&2; exit 2; }
cd "$DIR"
CI="$DIR/.gitlab-ci.yml"
var() { [ -f "$CI" ] && sed -n "s/^ *$1: *//p" "$CI" | head -1 | sed "s/^['\"]*//; s/['\"]* *$//" || true; }
export CI_PROJECT_NAME="$MOD" _WEB_ROOT="$(python3 -c "import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$ROOT/web" "$DIR")"
export _CSPELL_WORDS="$(var _CSPELL_WORDS)" _CSPELL_IGNORE_PATHS="$(var _CSPELL_IGNORE_PATHS)" _CSPELL_FLAGWORDS="$(var _CSPELL_FLAGWORDS)"
# Template defaults: project dictionary .cspell-project-words.txt (if present), standard files ignored.
d="$(var _CSPELL_DICTIONARY)"; [ -z "$d" ] && [ -f .cspell-project-words.txt ] && d=.cspell-project-words.txt
export _CSPELL_DICTIONARY="$d" _CSPELL_IGNORE_STANDARD_FILES="${_CSPELL_IGNORE_STANDARD_FILES:-$(var _CSPELL_IGNORE_STANDARD_FILES)}"
# prepare-cspell.php rewrites ./.cspell.json in place; keep the module's own file (if any) intact.
BACKUP=""; OWN=0
if [ -f .cspell.json ]; then OWN=1; BACKUP="$(mktemp)"; cp .cspell.json "$BACKUP"; else cp "$HERE/cspell.template.json" .cspell.json; fi
cleanup() { if [ "$OWN" = 1 ]; then cp "$BACKUP" .cspell.json; rm -f "$BACKUP"; else rm -f .cspell.json; fi; rm -f _cspell_unrecognized_words.txt _cspell_updated_project_words.txt; }
trap cleanup EXIT
php "$HERE/prepare-cspell.php" >/dev/null
npx --yes cspell@9 -c .cspell.json --show-context --no-progress "$@" . && rc=0 || rc=$?
exit $rc
