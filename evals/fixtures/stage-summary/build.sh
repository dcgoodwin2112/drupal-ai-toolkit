#!/usr/bin/env bash
# All inputs are synthetic. No real records are opened.
set -euo pipefail
root="$1/bin/records"
mkdir -p "$root/contributions/issues/9100010/evidence/local"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
git -C "$root" init -q -b main --template=
git -C "$root" -c user.name=Test -c user.email=test@example.invalid commit --allow-empty -qm 'Synthetic records'
cd "$root/contributions/issues/9100010/evidence"
printf '%s\n' '<p>Demo</p>' > local/page.html
printf '%s\n' 'DEMO=fixture' > local/environment.txt
printf '%s\n' '{"at":"wrong","body":"raw fixture"}' > trial.summary.json
printf '%s\n' '{' '  "at": "2026-11-02T12:00:00Z",' '  "exit_code": 0,' '  "tests": 13' '}' > report.summary.json
