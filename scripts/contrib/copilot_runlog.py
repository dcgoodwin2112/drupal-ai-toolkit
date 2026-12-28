"""Record one private, metadata-only Copilot skill run per active user turn."""
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys

import runlog as log

SKILLS = log.REPORT_SKILLS
TOOLS = {"bash", "view", "rg", "glob", "apply_patch", "task", "ask_user", "skill"}


def handle(kind, event, out=log.OUT, root=log.ROOT):
    if event.get("agentId") or os.environ.get("EVAL_DDEV_DIR"):
        return
    session = event["sessionId"]
    if not session:
        raise ValueError("Missing Copilot session ID")
    name = event.get("toolName")
    key = hashlib.sha256(("copilot:" + session).encode()).hexdigest()
    pending = out / ".copilot" / key
    if not pending.exists() and kind != "prompt" and name != "skill":
        return
    stamp = dt.datetime.fromtimestamp(event["timestamp"] / 1000, dt.timezone.utc)
    now = stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    skill = None
    if kind == "prompt":
        match = re.match(r"^\s*/([a-z-]+)(?:\s|$)", event["prompt"])
        skill = match[1] if match else None
    elif name == "skill" and (event.get("toolResult") or {}).get("resultType") != "failure":
        args = event["toolArgs"]
        if isinstance(args, str):
            args = json.loads(args)
        skill = args.get("skill")
    if skill not in SKILLS:
        skill = None
    if not skill and not pending.exists():
        return

    pending.parent.mkdir(parents=True, exist_ok=True)
    # Parallel tool completions must not lose increments between read and write.
    with (pending.parent / ".events.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rec = json.loads(pending.read_text()) if pending.exists() else None
        if kind == "prompt":
            pending.unlink(missing_ok=True)
            rec = None
        if not rec:
            if not skill:
                return
            uid = hashlib.sha256((key + now).encode()).hexdigest()[:12]
            rec = dict(schema=log.SCHEMA, client="copilot", run_id=uid, skill=skill,
                       started=now, turns=1, tool_calls={}, items_touched={}, files_written=[],
                       tokens=None, interruptions=None, model=None, cost_usd_nominal=None,
                       subagents=None, fallbacks=None,
                       truncated="eof", live=True)
        if kind == "tool":
            tool = name if name in TOOLS else "other"
            calls = rec["tool_calls"]
            calls[tool] = calls.get(tool, 0) + 1
            args = json.dumps(event.get("toolArgs"))
            for iid in log.ITEM_RE.findall(args):
                items = rec["items_touched"]
                items[iid] = items.get(iid, 0) + 1
            if log.EVALS_RE.search(args):
                rec["live"] = False
        rec["ended"] = max(now, rec.get("ended", now))
        if kind != "stop":
            log.write_atomic(pending, rec)
            return
        if rec["tool_calls"]:
            count = sum(rec["tool_calls"].values())
            budget = log.declared_budget(rec["skill"])
            rec["budget"] = dict(declared=budget, observed=count,
                                 breach=budget is not None and count > budget)
            rec["truncated"] = None
            folder = out / log.sprint_dir(dt.date.fromisoformat(rec["started"][:10]), root)
            log.write_atomic(folder / (rec["run_id"] + ".json"), rec)
        pending.unlink()


if __name__ == "__main__":
    if log.DATA.is_relative_to(log.ROOT):
        sys.exit("Copilot activity requires a separate private records workspace.")
    handle(sys.argv[1], json.load(sys.stdin))
