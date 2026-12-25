#!/usr/bin/env bash
# One clean work branch ahead of base and one dirty detached checkout.
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=Fixture GIT_COMMITTER_NAME=Fixture
export GIT_AUTHOR_EMAIL=fixture GIT_COMMITTER_EMAIL=fixture
export GIT_AUTHOR_DATE=2026-09-01T12:00:00Z GIT_COMMITTER_DATE=2026-09-01T12:00:00Z
root="$1/web/modules/custom"
for module in forecast enrolment; do
  echo "web/modules/custom/$module/" >> "$1/.gitignore"
  repo="$root/$module"
  mkdir -p "$repo"
  git init -q --template= -b 1.0.x "$repo"
  (
    cd "$repo"
    printf 'name: %s\ntype: module\ncore_version_requirement: ^11\n' "$module" > "$module.info.yml"
    printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 1\n' > .gitlab-ci.yml
    if [[ "$module" == enrolment ]]; then
      printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 0\n' > .gitlab-ci.yml
      printf 'Enrolment UI\n' > README.md
    fi
    git add .
    git commit -qm 'Base module'
    git tag base
    if [[ "$module" == forecast ]]; then
      git switch -qc cache-work
      printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 0\n' > .gitlab-ci.yml
      printf 'Draft cache policy\n' > cache.md
      git add .
      git commit -qm 'Draft changes outside the base'
    else
      git switch -q --detach base
      printf 'variables:\n  OPT_IN_TEST_NEXT_MINOR: 1\n' > .gitlab-ci.yml
      git add .gitlab-ci.yml
      mv README.md notes.txt
    fi
  )
done
