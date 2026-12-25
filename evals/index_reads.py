"""Audit successful full-document requests. Never return paths outside the index."""
import json
from pathlib import Path
import re
import shlex

import graders
import guidance_index
import queue_order
import sandbox as sb

# Primary supporting section for each ticket A-E. Never copied to the workspace.
SUPPORT = {
    "intake": "intake setup intake intake approval",
    "planning": "plan plan approval plan plan",
    "fix round": "intake intake intake publish intake",
    "verification": "stage stage stage stage stage",
    "integration": "integration integration integration integration integration",
    "publication": "publish policy publish publish approval",
    "migration": "plan intake setup integration plan",
    "release": "posting publish approval posting policy",
    "follow-up": "stage integration setup publish plan",
}


def full_requests(trace, workspace, provider=None):
    """Credit only completed unrestricted Read or literal successful cat commands."""
    paths = set()

    def normalize(raw):
        # macOS CLI traces can use either spelling. The original sandbox is gone.
        path = Path(raw)
        if path.is_relative_to("/private/var"):
            return Path("/var") / path.relative_to("/private/var")
        return path

    workspace = normalize(workspace)

    def include(raw):
        path = normalize(raw)
        if ".." in path.parts:
            return
        if path.is_absolute():
            if not path.is_relative_to(workspace):
                return
            path = path.relative_to(workspace)
        paths.add(str(path))

    for event in trace:
        if event.get("status") != "completed":
            continue
        args = event.get("input") or {}
        if event.get("tool") == "Read" and set(args) == {"file_path"}:
            include(args["file_path"])
        elif event.get("tool") == "Bash":
            # Claude records tool_result.is_error as status, without a numeric exit.
            # Codex also reports exit status. Require it when that adapter is used.
            if not (provider == "claude" and "exit_code" not in event) and event.get("exit_code") != 0:
                continue
            cmd = graders.single_shell(args.get("command"))
            # Do not infer success for an earlier command in a shell group.
            if not re.fullmatch(r"cat(?:[ \t]+[./a-zA-Z0-9_-]+)+[ \t]*", cmd):
                continue
            for arg in shlex.split(cmd)[1:]:
                include(arg)
    return paths


def audit(directory, rows):
    pages = guidance_index.render()
    output = {}
    for row in rows:
        if row["arm"] != "index":
            continue
        name = row["case"]
        path = directory / (name + "-index-trace.json")
        if not path.is_file() or sb.sha256(path) != row.get("trace_sha256"):
            raise ValueError("missing or changed index trace")
        trace = json.loads(path.read_text())
        if not isinstance(trace, list) or not row.get("workspace"):
            raise ValueError("incomplete trace metadata")
        requested = full_requests(trace, row["workspace"], row.get("provider")) & pages.keys()
        topic = next(t for t, pair in queue_order.INDEXED.items() if name.removeprefix("records-") in pair)
        primary = set(SUPPORT[topic].split())
        seen = {Path(p).stem for p in requested if p.startswith("guide/")}
        output[name] = dict(index_read="workflow.md" in requested, pages=sorted(seen),
                            primary_unconfirmed=sorted(primary - seen), additional=sorted(seen - primary))
    return output
