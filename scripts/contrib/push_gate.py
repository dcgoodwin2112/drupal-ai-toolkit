"""Read-only destination checks for Claude and Codex PreToolUse events."""
import json
import os
import re
import shlex
import subprocess
import sys

# Never run command text.
PUSH = re.compile(r"""(?:^|[\s;&|(/])git['"]?\s+(?:(?:-[Cc]\s*\S+|--\S+)\s+)*['"]?push\b""")


def permitted(event):
    tool = event.get("tool_input", {})
    cmd = tool.get("command", tool.get("cmd", ""))
    if isinstance(cmd, list):
        args = cmd
        raw = " ".join(args)
    else:
        raw = cmd
        try:
            args = shlex.split(raw)
        except ValueError:
            return not PUSH.search(raw)
    if len(args) == 3 and os.path.basename(args[0]) in ("bash", "zsh", "sh") and args[1] in ("-c", "-lc"):
        raw = args[2]
        try:
            args = shlex.split(raw)
        except ValueError:
            return not PUSH.search(raw)
    if not PUSH.search(raw) and not any(os.path.basename(a) == "git" and "push" in args[i+1:]
                                        for i, a in enumerate(args)):
        return True
    return False


if __name__ == "__main__":
    try:
        if permitted(json.load(sys.stdin)):
            sys.exit(0)
    except (OSError, ValueError, AttributeError, TypeError, subprocess.SubprocessError):
        pass
    print("push-gate: Hand all pushes to the user.", file=sys.stderr)
    sys.exit(2)
