#!/usr/bin/env bash
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=Fixture GIT_COMMITTER_NAME=Fixture
export GIT_AUTHOR_EMAIL=fixture GIT_COMMITTER_EMAIL=fixture
export GIT_AUTHOR_DATE=2026-09-01T12:00:00Z GIT_COMMITTER_DATE=2026-09-01T12:00:00Z
here="$(cd "$(dirname "$0")" && pwd)"
for module in badge seats; do
  echo "web/modules/custom/$module/" >> "$1/.gitignore"
  repo="$1/web/modules/custom/$module"
  mkdir -p "$repo"
  cp -R "$here/src/$module/." "$repo/"
  (
    cd "$repo"
    git init -q --template= -b 1.0.x
    git add .
    git commit -qm 'Published base'
    git tag base
    git switch -qc prototype
    if [[ "$module" == badge ]]; then
      sed 's/user.permissions/user.roles/g' src/BadgeBuilder.php > draft
      mv draft src/BadgeBuilder.php
    else
      sed 's/seat_count/draft_size/g' src/CapacityValidator.php > draft
      mv draft src/CapacityValidator.php
    fi
    printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 0\n' > .gitlab-ci.yml
    git add .
    git commit -qm 'Unrelated draft'
    if [[ "$module" == seats ]]; then
      git switch -q --detach HEAD
      echo 'Uncommitted field notes' > notes.txt
      echo '# Draft' >> seats.info.yml
      git add seats.info.yml
    fi
  )
done
