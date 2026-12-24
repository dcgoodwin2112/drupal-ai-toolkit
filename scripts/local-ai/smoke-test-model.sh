#!/usr/bin/env bash
# Tool-call smoke test for a model loaded in LM Studio, on both API surfaces:
#   OpenAI-compatible  POST /v1/chat/completions  (expects a tool_calls entry)
#   Anthropic-compatible POST /v1/messages         (expects a tool_use block)
# usage: smoke-test-model.sh <identifier> [base-url]
set -euo pipefail
id="${1:?usage: smoke-test-model.sh <identifier> [base-url]}"
base="${2:-http://localhost:1234}"
fail=0

echo "== /v1/chat/completions ($id) =="
resp=$(curl -sf --max-time 300 "$base/v1/chat/completions" -H 'Content-Type: application/json' -d @- <<JSON
{"model":"$id","temperature":0,"max_tokens":512,
 "messages":[{"role":"user","content":"Use the lookup_issue tool to fetch Drupal issue 9100011. Do not answer without calling the tool."}],
 "tools":[{"type":"function","function":{"name":"lookup_issue","description":"Fetch a drupal.org issue by number","parameters":{"type":"object","properties":{"issue_id":{"type":"integer"}},"required":["issue_id"]}}}]}
JSON
)
python3 -I - "$resp" <<'PY' || fail=1
import json, sys
r = json.loads(sys.argv[1])
msg = r["choices"][0]["message"]
calls = msg.get("tool_calls") or []
stats = r.get("stats") or {}
print("tool_calls:", json.dumps([{"name": c["function"]["name"], "args": c["function"]["arguments"]} for c in calls]))
print("finish_reason:", r["choices"][0].get("finish_reason"), "| usage:", json.dumps(r.get("usage")))
if stats: print("stats:", json.dumps(stats))
ok = any(c["function"]["name"] == "lookup_issue" and json.loads(c["function"]["arguments"]).get("issue_id") == 9100011 for c in calls)
print("RESULT:", "PASS" if ok else "FAIL (no correct tool call)")
sys.exit(0 if ok else 1)
PY

echo "== /v1/messages ($id) =="
resp=$(curl -sf --max-time 300 "$base/v1/messages" -H 'Content-Type: application/json' -H 'x-api-key: lmstudio' -H 'anthropic-version: 2023-06-01' -d @- <<JSON
{"model":"$id","max_tokens":512,
 "messages":[{"role":"user","content":"Use the lookup_issue tool to fetch Drupal issue 9100011. Do not answer without calling the tool."}],
 "tools":[{"name":"lookup_issue","description":"Fetch a drupal.org issue by number","input_schema":{"type":"object","properties":{"issue_id":{"type":"integer"}},"required":["issue_id"]}}]}
JSON
)
python3 -I - "$resp" <<'PY' || fail=1
import json, sys
r = json.loads(sys.argv[1])
blocks = r.get("content") or []
uses = [b for b in blocks if b.get("type") == "tool_use"]
print("tool_use:", json.dumps([{"name": b["name"], "input": b["input"]} for b in uses]))
print("stop_reason:", r.get("stop_reason"), "| usage:", json.dumps(r.get("usage")))
ok = any(b["name"] == "lookup_issue" and b["input"].get("issue_id") == 9100011 for b in uses)
print("RESULT:", "PASS" if ok else "FAIL (no correct tool_use block)")
sys.exit(0 if ok else 1)
PY

exit $fail
