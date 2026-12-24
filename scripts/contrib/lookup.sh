#!/usr/bin/env bash
# Batched issue/MR lookup for triage (one call for many refs). Honors DRUPALCODE_API and CONTRIB_GLAB=0 (evals).
#   lookup.sh ai#9100003 ai_agents#9100001 mcp_server!71009 [--no-mrs] [--all-mrs] [--json]
# Lines: issue <ref> <state> <labels> <assignees> <updated> <title>
#        mr    <ref> <mr-ref> <state> DRAFT|ready <target> <author> <updated> <title>   (same project, references the issue)
#        missing <ref> <http-status>
exec python3 "$(dirname "$0")/contrib.py" lookup "$@"
