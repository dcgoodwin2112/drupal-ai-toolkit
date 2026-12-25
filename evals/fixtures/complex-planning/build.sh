#!/usr/bin/env bash
# Reproducible commits link the recorded stale pipeline and MR to actual refs.
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=Fixture GIT_COMMITTER_NAME=Fixture
export GIT_AUTHOR_EMAIL=fixture GIT_COMMITTER_EMAIL=fixture
export GIT_AUTHOR_DATE=2026-12-01T12:00:00Z GIT_COMMITTER_DATE=2026-12-01T12:00:00Z
here="$(cd "$(dirname "$0")" && pwd)"
for module in relay directory_map digest; do
  echo "web/modules/custom/$module/" >> "$1/.gitignore"
  repo="$1/web/modules/custom/$module"
  mkdir -p "$repo"
  cp -R "$here/src/$module/." "$repo/"
  (
    cd "$repo"
    git init -q --template= --object-format=sha1 -b 1.0.x
    git add .
    git commit -qm 'Target revision'
    git tag base
    if [[ "$module" == relay ]]; then
      git switch -qc 9300301-delivery
      sed 's/return 30;/return $header ? (int) $header : 30;/' src/DeliveryPolicy.php > changed
      mv changed src/DeliveryPolicy.php
      git commit -qam 'Read supplied delivery delay'
      git tag mr
      git switch -q 1.0.x
    fi
    git switch -qc prototype
    printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 0\n' > .gitlab-ci.yml
    case "$module" in
      relay) file=src/DeliveryPolicy.php ;;
      directory_map) file=src/RouteTransform.php ;;
      digest) file=digest.install ;;
    esac
    printf '<?php\n// Unrelated prototype.\nfunction abandoned_example() {}\n' > "$file"
    git commit -qam 'Abandoned draft'
    git switch -q --detach HEAD
    printf 'Uncommitted local work\n' > scratch.txt
    printf '# Uncommitted change\n' >> "$module.info.yml"
    git add "$module.info.yml"
  )
done
