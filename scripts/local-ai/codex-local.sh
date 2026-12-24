#!/usr/bin/env bash
# Run Codex non-interactively on the local LM Studio model (profile "local":
# qwen3-coder-next, workspace-write sandbox, no network). The sandbox is the
# isolation layer; this wrapper never passes danger-full-access.
#
# usage: codex-local.sh [codex exec options] "<prompt>"
# From a script, close stdin (`< /dev/null`): codex exec waits on an open one.
# Not the path for coding work: contributions/reference/local-models.md.
set -euo pipefail
export PATH="$HOME/.lmstudio/bin:$PATH"

MODEL="qwen3-coder-next"

if ! lms ps --json 2>/dev/null | python3 -I -c '
import json, sys
sys.exit(0 if any(m.get("identifier") == sys.argv[1] for m in json.load(sys.stdin)) else 1)' "$MODEL"; then
  echo "codex-local: $MODEL is not loaded in LM Studio. Run: scripts/local-ai/start-local-ai.sh drupal-ai" >&2
  exit 2
fi

for arg in "$@"; do
  case "$arg" in
    --dangerously-bypass-approvals-and-sandbox|danger-full-access)
      echo "codex-local: refusing to run without a sandbox." >&2; exit 2 ;;
  esac
done

exec codex exec --profile local --cd "$PWD" "$@"
