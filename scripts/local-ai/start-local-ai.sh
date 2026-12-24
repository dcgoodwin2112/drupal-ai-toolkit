#!/usr/bin/env bash
# Inspect or start an LM Studio profile. Preserve other sessions by default.
set -euo pipefail
export PATH="$HOME/.lmstudio/bin:$PATH"
profile=drupal-ai
dry=0
prune=0
reload=0
usage() {
  echo "usage: $0 [drupal-ai] [--dry-run] [--unload-others] [--reload-mismatched]"
}
for arg in "$@"; do
  case "$arg" in
    drupal-ai) profile="$arg" ;;
    --dry-run) dry=1 ;;
    --unload-others) prune=1 ;;
    --reload-mismatched) reload=1 ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
# model key | API identifier | requested context
want=(
  "qwen3-coder-next-mlx|qwen3-coder-next|65536"
  "qwen3.8-27b-mlx|qwen3.8-27b|65536"
)
apply_lms() {
  if (( dry )); then
    printf 'lms'
    printf ' %q' "$@"
    printf '\n'
  else
    lms "$@"
  fi
}
# Inspect every conflict before changing any session.
inventory=$(lms ps --json | python3 -I -c '
import json,sys
rows=json.load(sys.stdin)
if not isinstance(rows,list):
    sys.exit("Invalid LM Studio inventory")
for m in rows:
    if m.get("type")=="llm":
        print(m["identifier"],m["modelKey"],m["contextLength"],sep="\t")')
while IFS=$'\t' read -r id key context; do
  [[ -n "$id" ]] || continue
  for spec in "${want[@]}"; do
    IFS='|' read -r target alias_id length <<<"$spec"
    if [[ "$alias_id" == "$id" && ( "$target" != "$key" || "$length" != "$context" ) ]] && (( ! reload )); then
      echo "$id is loaded with different settings. Review --dry-run --reload-mismatched first." >&2
      exit 3
    fi
  done
done <<<"$inventory"
status_rc=0
status=$(lms server status 2>&1) || status_rc=$?
if grep -qi 'not running' <<<"$status"; then
  apply_lms server start
elif (( status_rc )); then
  echo "$status" >&2
  exit "$status_rc"
fi
while IFS=$'\t' read -r id key context; do
  [[ -n "$id" ]] || continue
  keep=0
  for spec in "${want[@]}"; do
    IFS='|' read -r target alias_id length <<<"$spec"
    if [[ "$alias_id" == "$id" ]]; then
      keep=1
      if [[ "$target" != "$key" || "$length" != "$context" ]]; then
        apply_lms unload "$id"
      fi
      break
    fi
  done
  if (( prune && ! keep )); then
    apply_lms unload "$id"
  fi
done <<<"$inventory"
for spec in "${want[@]}"; do
  IFS='|' read -r target alias_id length <<<"$spec"
  if ! grep -Fxq -- "$alias_id"$'\t'"$target"$'\t'"$length" <<<"$inventory"; then
    apply_lms load "$target" --context-length "$length" --identifier "$alias_id" --yes
  fi
done
if (( ! dry )); then
  curl -sf --max-time 5 http://localhost:1234/v1/models >/dev/null
  echo "LM Studio API ready on port 1234 (profile $profile)"
fi
