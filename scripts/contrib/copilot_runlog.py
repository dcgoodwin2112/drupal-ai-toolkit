"""Record one private, metadata-only Copilot skill run per active user turn."""
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys

import data_dir

TOOLS = {"bash", "view", "rg", "glob", "apply_patch", "task", "ask_user", "skill"}


def handle(kind, event, out, root):
    if event.get("agentId") or os.environ.get("EVAL_DDEV_DIR"):
        return
    # Import inside the hook boundary: runlog resolves the records directory on import.
    import runlog as log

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
    elif kind == "tool" and name == "skill" and (event.get("toolResult") or {}).get("resultType") != "failure":
        args = event["toolArgs"]
        if isinstance(args, str):
            args = json.loads(args)
        skill = args.get("skill")
    if skill not in log.REPORT_SKILLS:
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
                       truncated="eof")
        if kind in ("tool", "failure"):
            tool = name if name in TOOLS else "other"
            calls = rec["tool_calls"]
            calls[tool] = calls.get(tool, 0) + 1
            args = json.dumps(event.get("toolArgs"))
            for iid in log.ITEM_RE.findall(args):
                items = rec["items_touched"]
                items[iid] = items.get(iid, 0) + 1
            if log.EVALS_RE.search(args):
                rec["eval_calls"] = rec.get("eval_calls", 0) + 1
        rec["ended"] = max(now, rec.get("ended", now))
        if kind != "stop":
            log.write_atomic(pending, rec)
            return
        if rec["tool_calls"]:
            count = sum(rec["tool_calls"].values())
            rec["live"] = log.is_live(rec["skill"], rec["items_touched"], rec.pop("eval_calls", 0), count)
            budget = log.declared_budget(rec["skill"])
            rec["budget"] = dict(declared=budget, observed=count,
                                 breach=budget is not None and count > budget)
            rec["truncated"] = None
            folder = out / log.sprint_dir(dt.date.fromisoformat(rec["started"][:10]), root)
            log.write_atomic(folder / (rec["run_id"] + ".json"), rec)
        pending.unlink()


def main():
    try:
        if os.environ.get("EVAL_DDEV_DIR"):
            return
        out = data_dir.tracking_root() / "contributions/runs"
        handle(sys.argv[1], json.load(sys.stdin), out, data_dir.TOOLKIT)
    except SystemExit as error:
        print(f"Copilot activity skipped: {error}", file=sys.stderr)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as error:
        # Event data and private paths can appear in exception messages.
        print(f"Copilot activity skipped: {type(error).__name__}", file=sys.stderr)


if __name__ == "__main__":
    main()
