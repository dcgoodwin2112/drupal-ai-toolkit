#!/usr/bin/env bash
# Start LM Studio's local server and load a model profile.
#
# The drupal-ai profile unloads other active models.
set -euo pipefail
export PATH="$HOME/.lmstudio/bin:$PATH"

PROFILE="${1:-drupal-ai}"

# "<model key>|<api identifier>|<context length>"
case "$PROFILE" in
  drupal-ai)
    WANT=(
      "qwen3-coder-next-mlx|qwen3-coder-next|65536"
      "qwen3.8-27b-mlx|qwen3.8-27b|65536"
    ) ;;
  *) echo "usage: $(basename "$0") [drupal-ai]" >&2; exit 2 ;;
esac

# "The server is not running." also contains "running".
if lms server status 2>&1 | grep -qi "not running"; then
  lms server start
fi

# Loaded LLMs as "identifier<TAB>modelKey<TAB>contextLength" lines.
loaded() {
  lms ps --json 2>/dev/null | python3 -I -c '
import json, sys
for m in json.load(sys.stdin):
    if m.get("type") == "llm":
        print(m["identifier"], m["modelKey"], m["contextLength"], sep="\t")'
}

wanted_ids=()
for spec in "${WANT[@]}"; do wanted_ids+=("${spec#*|}"); done
wanted_ids=("${wanted_ids[@]%%|*}")

# Unload anything outside the profile.
while IFS=$'\t' read -r id key ctx; do
  [ -z "$id" ] && continue
  keep=false
  for w in "${wanted_ids[@]}"; do [ "$w" = "$id" ] && keep=true; done
  if ! $keep; then
    echo "Unloading $id ($key): not in profile '$PROFILE'."
    lms unload "$id"
  fi
done < <(loaded)

# Load (or reload with the right context) each profile model.
for spec in "${WANT[@]}"; do
  IFS='|' read -r key id ctx <<<"$spec"
  line=$(loaded | awk -F'\t' -v id="$id" '$1 == id' || true)
  if [ -n "$line" ] && [ "$(cut -f3 <<<"$line")" = "$ctx" ]; then
    echo "$id already loaded with context $ctx."
    continue
  fi
  [ -n "$line" ] && lms unload "$id"
  lms load "$key" --context-length "$ctx" --identifier "$id" --yes
done

curl -sf --max-time 5 http://localhost:1234/v1/models >/dev/null \
  && echo "LM Studio API ready at http://localhost:1234/v1 (container: http://host.docker.internal:1234), profile: $PROFILE"
