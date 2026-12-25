"""Diagnostic read counts for build traces. Never execute shell text or open model paths."""
import os
from pathlib import Path
import re
import shlex

from graders import shell_actions


def base_tags(root):
    """Snapshot only loose base tags of the synthetic modules before the agent runs."""
    result = {}
    for tag in (root / "web/modules/custom").glob("*/.git/refs/tags/base"):
        value = tag.read_text().strip()
        if re.fullmatch("[a-f0-9]{40,64}", value):
            result[str(tag.parents[3].relative_to(root))] = value
    return result


def counts(trace, root, bases):
    """Count completed literal Read, cat and git show requests by path, revision and range."""
    result = dict(file_reads=0, repeat_ranges=0, overlapping_ranges=0, guide_reads=0,
                  failed_shells=0, unclassified_shells=0, source_reads=0, repeated_source=0)
    seen = {}
    root = str(Path(root).resolve())

    def relative(name):
        path = os.path.normpath(name)
        if not os.path.isabs(path):
            return path
        # macOS traces may use /private/var or its /var alias.
        if root.startswith("/private/var/") and path.startswith("/var/"):
            path = "/private" + path
        return os.path.relpath(path, root)

    def record(name, ref=None, start=1, limit=None):
        key = (relative(name), ref)
        span = (start, start + limit if limit else float("inf"))
        prev = seen.setdefault(key, set())
        result["file_reads"] += 1
        result["guide_reads"] += int(key[0].startswith(("contributions/reference/", "REVIEWERS", "contributions/README")))
        if key[0].startswith("web/modules/"):
            result["source_reads"] += 1
            result["repeated_source"] += int(span in prev)
        if span in prev:
            result["repeat_ranges"] += 1
        elif any(span[0] < b and a < span[1] for a, b in prev):
            result["overlapping_ranges"] += 1
        prev.add(span)

    def parse(part):
        try:
            args = shlex.split(part)
        except ValueError:
            return False
        if not args or any(c in part for c in "$*?[]`<>|"):
            return False
        if args[0] == "cat" and len(args) > 1 and all(not a.startswith("-") for a in args[1:]):
            for name in args[1:]:
                record(name)
            return True
        if args[0] == "git":
            repo = "."
            if args[1:2] == ["-C"] and len(args) > 2:
                repo, args = relative(args[2]), args[2:]
            if args[1:2] == ["show"] and len(args) > 2:
                if any(":" not in a or a.startswith("-") for a in args[2:]):
                    return False
                for token in args[2:]:
                    ref, path = token.split(":", 1)
                    if ref in ("base", "refs/tags/base"):
                        ref = bases.get(repo, ref)
                    record(os.path.join(repo, path), ref)
                return True
        return False

    for event in trace:
        tool = event.get("tool")
        data = event.get("input") or {}
        if event.get("status") != "completed" or event.get("exit_code", 0) != 0:
            result["failed_shells"] += int(tool == "Bash")
            continue
        if not isinstance(data, dict):
            continue
        if tool == "Read" and isinstance(data.get("file_path"), str):
            offset, limit = data.get("offset"), data.get("limit")
            if all(n is None or type(n) is int for n in (offset, limit)):
                record(data["file_path"], start=max(1, offset or 1), limit=limit)
        elif tool == "Bash":
            cmd = shell_actions(data.get("command", ""))
            # Ignore compound shell scripts that change directories or embed data.
            if re.search(r"\b(?:cd|pushd)\s|<<|['\"][^'\"]*[;\n&][^'\"]*['\"]", cmd):
                result["unclassified_shells"] += 1
                continue
            parsed = [parse(part) for part in re.split(r"&&|[;\n]", cmd) if part.strip()]
            result["unclassified_shells"] += int(not parsed or not all(parsed))
    return result
