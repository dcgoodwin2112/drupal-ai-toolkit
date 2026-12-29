#!/usr/bin/env bash
# One-call review/build context. Honors DRUPALCODE_API and CONTRIB_GLAB=0 (evals); notes need glab auth on live drupalcode (--no-notes otherwise).
#   context.sh <project>#<iid> [--mr <iid>] [--no-notes] [--json]
# Successful text output starts with a fetch coverage comment. MR numbers there are positions in the returned rows.
# Zero non-system notes is a completed fetch. Missing and skipped sources are unknown.
# Lines: issue <ref> <state> <labels> <assignees> <updated> <title> <url>
#        description <ref> <<< … >>>
#        mr <ref> <mr-ref> <state> DRAFT|ready <source> <target> <head-sha> <author> <updated> <changes> <title> <url>
#        description <mr-ref> <<< … >>>  (only when the MR has one)
#        pipeline <mr-ref> <id> <status> <sha> <url>
#        status unverified = none of the returned pipeline revisions matched the MR head.
#        For a merged-results pipeline, verify target and parents independently.
#        note issue|mr <id> <author> <created> <<< … >>>
#        missing <what> <status>
exec python3 "$(dirname "$0")/contrib.py" context "$@"
