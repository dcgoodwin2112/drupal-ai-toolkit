"""Codex exec transport for the recorded-fixture suite."""
import json
import os
from pathlib import Path
import subprocess
import time


def command(prompt, pin=None):
    # CLI overrides apply only to this invocation. Never trust a generated workspace.
    args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config",
            "--disable", "hooks", "--disable", "shell_snapshot", "--enable", "network_proxy"]
    for option in ('approval_policy="never"', 'web_search="disabled"', 'default_permissions="fixture"',
                   'permissions.fixture.extends=":workspace"', 'permissions.fixture.network.enabled=true',
                   'permissions.fixture.network.domains={"127.0.0.1"="allow"}',
                   'shell_environment_policy.inherit="all"', 'shell_environment_policy.exclude=["CODEX_HOME"]',
                   'allow_login_shell=false'):
        args += ["-c", option]
    return args + (["--model", pin] if pin else []) + [prompt]


def invoke(prompt, sbx, env, timeout, pin=None):
    # Authentication stays with the CLI. The sandbox has its own HOME and shims.
    env = dict(env, CODEX_HOME=os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    cmd = command(prompt, pin)
    cmd[-1:-1] = ["-c", "shell_environment_policy.set.PATH=" + json.dumps(env["PATH"])]
    return subprocess.run(cmd, cwd=sbx.dir, env=env, capture_output=True,
                          text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def parse(stdout):
    trace, last, error, usage, model = [], "", None, None, None
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue  # CLI diagnostics can precede the event stream.
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message":
                last = item["text"]
            elif item["type"] == "command_execution":
                trace.append({"tool": "Bash", "input": {"command": item["command"]},
                              "exit_code": item.get("exit_code"), "status": item.get("status")})
            elif item["type"] == "file_change":
                for change in item.get("changes", []):
                    trace.append({"tool": "Write" if change["kind"] == "add" else "Edit",
                                  "input": {"file_path": change["path"]}})
            elif item["type"] not in ("reasoning", "error", "todo_list"):
                trace.append({"tool": item["type"], "input": {}})
        elif kind == "turn.completed":
            usage = event["usage"]
        elif kind == "turn.failed":
            error = event.get("error", {}).get("message", "turn failed")
        if event.get("model"):
            model = event["model"]
    if not usage or not last:
        error = error or "incomplete Codex response"
    if usage:
        cached = usage.get("cached_input_tokens", 0)
        usage = dict(usage, cache_read_input_tokens=cached, input_tokens=max(0, usage["input_tokens"] - cached))
    return dict(last_message=last, trace=trace, model=model, usage=usage, cost=None,
                turns=len(trace) + 1, error=error)


def execute(prompt, sbx, env, timeout, pin):
    start = time.monotonic()
    try:
        r = invoke(prompt, sbx, env, timeout, pin)
    except subprocess.TimeoutExpired:
        return {"error": "Codex timeout after %ss" % timeout}
    if r.returncode:
        return {"error": "Codex exit %d: %s" % (r.returncode, r.stderr[-500:])}
    try:
        result = parse(r.stdout)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return {"error": "Invalid Codex event: %s" % type(exc).__name__}
    if pin and result["model"] and result["model"] != pin:
        result["error"] = "unexpected Codex model"
    return dict(result, duration=time.monotonic() - start, model_requested=pin)
