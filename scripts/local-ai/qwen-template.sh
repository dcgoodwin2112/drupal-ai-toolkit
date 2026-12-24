#!/usr/bin/env bash
# Set the default thinking level in Qwen3.8-27B's chat template.
#
#   qwen-template.sh status                   level in the file on disk
#   qwen-template.sh served                   level LM Studio renders now (one 1-token request)
#   qwen-template.sh low|medium|xhigh|off     edit the default in the file
#   qwen-template.sh restore                  put the downloaded template back
#
# Why: LM Studio's MLX engine passes no reasoning setting into the template, so the
# template default (xhigh) is the only control on /v1/chat/completions
# (lmstudio-bug-tracker #2413). LM Studio holds the template in its in-memory model index,
# not the file: a model reload, `lms ls` and moving the directory do not refresh it
# (verified 2026-11-12), so an edit is served only once LM Studio itself restarts. Check
# with `served`. Every edit starts from chat_template.jinja.orig, saved on first use.
# A re-download removes the edit.
# Clients that render the prompt themselves (ask.sh, LOCAL_THINKING) do not depend on this.
set -euo pipefail
export PATH="$HOME/.lmstudio/bin:$PATH"

DIR="${QWEN_27B_DIR:-$HOME/.lmstudio/models/lmstudio-community/Qwen3.8-27B-MLX-6bit}"
ID="qwen3.8-27b"
TPL="$DIR/chat_template.jinja"
ORIG="$TPL.orig"
EFFORT_LINE="{%- set resolved_reasoning_effort = reasoning_effort|default('xhigh') %}"
OFF_LINE="{%- if enable_thinking is undefined %}{%- set enable_thinking = false %}{%- endif %}"

[ -f "$TPL" ] || { echo "no template at $TPL" >&2; exit 1; }

status() {
  if grep -qF "$OFF_LINE" "$TPL"; then echo "off"
  else sed -n "s/.*reasoning_effort|default('\([a-z]*\)').*/\1/p" "$TPL" | head -1
  fi
}

# The level LM Studio renders: read from the formatted prompt of one request.
served() {
  lms ps --json 2>/dev/null | grep -q "\"identifier\": *\"$ID\"" || { echo "not loaded"; return; }
  log=$(mktemp)
  lms log stream --source model --filter input >"$log" 2>&1 &
  pid=$!
  sleep 2
  curl -s --max-time 120 http://127.0.0.1:1234/v1/chat/completions -H 'Content-Type: application/json' \
    -d "{\"model\":\"$ID\",\"messages\":[{\"role\":\"user\",\"content\":\"Say hi.\"}],\"max_tokens\":1}" >/dev/null || true
  sleep 1
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  if grep -q "Reasoning effort is set to" "$log"; then sed -n 's/.*Reasoning effort is set to \([a-z]*\)\..*/\1/p' "$log" | head -1
  elif grep -q "<|im_start|>assistant" "$log"; then
    if tr -d '\n' <"$log" | grep -q "<think></think>"; then echo "off"; else echo "medium"; fi
  else echo "unknown (no prompt captured)"
  fi
  rm -f "$log"
}

case "${1:-status}" in
  status) echo "on disk: $(status)"; exit 0 ;;
  served) echo "served: $(served)"; exit 0 ;;
  restore)
    [ -f "$ORIG" ] || { echo "no backup at $ORIG: the template is unmodified" >&2; exit 1; }
    cp "$ORIG" "$TPL" ;;
  low|medium|xhigh|off)
    [ -f "$ORIG" ] || cp "$TPL" "$ORIG"
    grep -qF "$EFFORT_LINE" "$ORIG" || { echo "the downloaded template has no '$EFFORT_LINE' line: upstream changed it, edit by hand" >&2; exit 1; }
    LEVEL="$1" EFFORT_LINE="$EFFORT_LINE" OFF_LINE="$OFF_LINE" python3 -I - "$ORIG" "$TPL" <<'PY'
import os, sys
text = open(sys.argv[1]).read()
level, line, off = os.environ["LEVEL"], os.environ["EFFORT_LINE"], os.environ["OFF_LINE"]
if level == "off":
    anchor = "{%- set reasoning_instructions = '' %}"
    assert text.count(anchor) == 1, "anchor line not found once"
    text = text.replace(anchor, off + "\n" + anchor)
else:
    text = text.replace(line, line.replace("'xhigh'", f"'{level}'"))
open(sys.argv[2], "w").write(text)
PY
    ;;
  *) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2 ;;
esac

disk=$(status)
now=$(served)
echo "on disk: $disk · served: $now"
[ "$disk" = "$now" ] || echo "LM Studio still serves its indexed copy: quit LM Studio (menu bar icon), run scripts/local-ai/start-local-ai.sh drupal-ai, then '$(basename "$0") served'."
