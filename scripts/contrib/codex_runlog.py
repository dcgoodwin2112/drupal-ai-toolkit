#!/usr/bin/env python3
"""Import only contribution metadata from a project Codex rollout, one record per active turn."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys

import runlog as log

SKILLS = "|".join((*log.TRACKED, "ai-sprint-hours"))
FILE = re.compile(r"\.(?:agents|claude)/skills/(" + SKILLS + r")/SKILL\.md\b")
NAMED = re.compile(r"(?:^|\s)[/$](" + SKILLS + r")\b")
# A read of SKILL.md alone is often maintenance, not a contribution.
HELPERS = {"hours": "ai-sprint-hours", "harvest": "ai-contrib-log", "sprint": "ai-sprint-radar",
           "lookup": "ai-sprint-radar", "refresh": "ai-contrib-log", "runlog": "ai-sprint-retro"}
HELPER = re.compile(r"""(?:^|[\s/;&|`'"])scripts/contrib/([a-z-]+)\.sh(?=$|[\s;&|`'"})\\])""")
KEYS = {"input": "input_tokens", "output": "output_tokens", "cache_read": "cached_input_tokens", "cache_write": "cache_write_input_tokens"}
LONG_REQUEST = 272_000  # above this many input tokens a whole request is billed at higher rates than log.PRICES holds


def current_model(root=log.ROOT):
    """Return only the current local session's latest model, never a dated default."""
    thread = os.environ.get("CODEX_THREAD_ID", "")
    if os.environ.get("EVAL_DDEV_DIR") or not re.fullmatch(r"[0-9a-fA-F-]{36}", thread):
        return None
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        path = next((home / "sessions").glob("*/*/*/rollout-*-" + thread + ".jsonl"), None)
        if not path:
            return None
        model, verified = None, False
        with path.open(errors="replace") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                payload = event.get("payload") or {}
                if event.get("type") == "session_meta":
                    if payload.get("id") != thread or not Path(payload["cwd"]).resolve().is_relative_to(root.resolve()):
                        return None
                    verified = True
                elif event.get("type") == "turn_context":
                    model = payload.get("model")
                elif event.get("type") == "event_msg" and payload.get("type") == "model_reroute":
                    model = payload.get("to_model")
        return model if verified else None
    except (OSError, TypeError, AttributeError, KeyError):
        return None


def turns(events):
    """Use cumulative usage deltas. Never persist commands, messages or reasoning."""
    totals, turn, previous = {}, None, None
    for event in events:
        data = event.get("payload") or {}
        if not isinstance(data, dict):
            continue
        kind, stamp = data.get("type"), event.get("timestamp")
        if kind == "task_started":
            if turn:
                previous = turn
                yield classify(turn)
            turn = dict(id=data.get("turn_id"), started=stamp, skill=None, skills=set(), helpers=set(), calls=Counter(),
                        items=Counter(), effort=Counter(), models=Counter(), tokens=Counter(),
                        fallbacks=0, interrupted=False, completed=False, evals=0, long=False)
        if not turn:
            continue
        turn["ended"] = stamp or turn["started"]
        if event.get("type") == "turn_context":
            for field, key in (("model", "models"), ("effort", "effort")):
                if data.get(field):
                    turn[key][data[field]] += 1
        elif kind == "model_reroute":
            turn["fallbacks"] += 1
            if data.get("to_model"):
                turn["models"][data["to_model"]] += 1
        elif kind == "user_message":
            match = NAMED.search(data.get("message") or "")
            if match:
                turn["skill"] = match[1]
        elif kind in ("custom_tool_call", "function_call", "local_shell_call"):
            name = data.get("name") or kind
            turn["calls"][name] += 1
            raw = str(data.get("input") or data.get("arguments") or data.get("action") or "")
            turn["items"].update(log.ITEM_RE.findall(raw))
            turn["evals"] += bool(log.EVALS_RE.search(raw))
            turn["skills"].update(FILE.findall(raw))
            turn["helpers"].update(HELPER.findall(raw))
        elif kind == "token_count":
            now = (data.get("info") or {}).get("total_token_usage") or {}
            if now:
                for key, field in KEYS.items():
                    turn["tokens"][key] += max(0, (now.get(field) or 0) - (totals.get(field) or 0))
                turn["long"] |= ((data["info"].get("last_token_usage") or {}).get("input_tokens") or 0) > LONG_REQUEST
                totals = now
        elif kind in ("task_complete", "turn_aborted"):
            turn["completed"] = True
            turn["interrupted"] = kind == "turn_aborted"
        if not turn["skill"] and previous and set(previous["items"]).intersection(turn["items"]):
            turn["skill"] = previous["skill"]
    if turn:
        yield classify(turn)


def classify(turn):
    if not turn["skill"] and len(turn["skills"]) == 1:
        skill = next(iter(turn["skills"]))
        helpers = turn["helpers"]
        if skill in log.WARN_SKILLS and helpers.intersection({"context", "reviewers", "claude-review"}):
            turn["skill"] = skill
        elif any(HELPERS.get(h) == skill for h in helpers):
            turn["skill"] = skill
    return turn


def extract(path, out=log.OUT, root=log.ROOT, active=None, model=None):
    records = log.read_records(path)
    meta = next((e["payload"] for e in records if e.get("type") == "session_meta"), {})
    if not meta.get("cwd") or not Path(meta["cwd"]).resolve().is_relative_to(root.resolve()):
        return []
    session = hashlib.sha256(("codex:" + (meta.get("id") or path.name)).encode()).hexdigest()[:12]
    written = []
    for t in turns(records):
        if not t["id"] or not t["started"] or not t["skill"] or not t["calls"]:
            continue
        if active and t["id"] != active:
            continue
        if model and not t["models"]:
            t["models"][model] = 1
        uid = hashlib.sha256(("codex:" + t["id"]).encode()).hexdigest()[:12]
        tokens = {k: t["tokens"][k] for k in KEYS}
        tokens["input"] = max(0, tokens["input"] - tokens["cache_read"] - tokens["cache_write"])
        mid = log.dominant(t["models"]) if t["models"] else None
        by_model = {mid: tokens} if mid and len(t["models"]) == 1 else {}
        budget, count = log.declared_budget(t["skill"]), sum(t["calls"].values())
        rec = dict(schema=log.SCHEMA, live=log.is_live(t["skill"], t["items"], t["evals"], sum(t["calls"].values())), client="codex", run_id=uid, skill=t["skill"], started=t["started"], ended=t["ended"],
                   truncated=None if active or t["completed"] else "eof", turns=count + 1, tool_calls=t["calls"],
                   files_written=[], items_touched=t["items"], tokens=tokens, interruptions=int(t["interrupted"]),
                   model=mid, models=t["models"], effort=t["effort"], fallbacks=t["fallbacks"], subagents=[],
                   tokens_by_model=by_model, cost_usd_nominal=None if t["long"] else log.nominal_cost(by_model),
                   budget=dict(declared=budget, observed=count, breach=budget is not None and count > budget))
        folder = out / log.sprint_dir(dt.date.fromisoformat(t["started"][:10]), root)
        dest = folder / (uid + ".json")
        if log.write_atomic(dest, rec):
            written.append(dest)
        if t["skill"] in log.WARN_SKILLS and mid and rec["live"]:
            for iid in log.dominant_items(rec):
                log.write_atomic(folder / "items" / (iid + "-" + uid + ".json"), dict(rec, item=iid, session=session))
    return written


def reviewers(sprint, root=log.ROOT):
    """Summarize only adapter receipts. Failed attempts never earn reviewer credit."""
    rows = ["item\tpass\tstatus\tserved\tclaims\tcost_usd\thead"]
    for path in sorted((log.records_root(root) / "contributions/issues").glob("[0-9]*/evidence/*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            r = json.loads(path.read_text())
            if not isinstance(r, dict) or not all(key in r for key in ("role", "served", "status", "head", "at")):
                continue
            if r["role"] == "cold-read":
                continue
            # Older receipts contain findings. New summaries contain only a count.
            claims = r["claims"] if path.name.endswith(".summary.json") else len(r["findings"])
            if not log.sprint_dir(dt.date.fromisoformat(r["at"][:10]), root).endswith("-sprint-%02d" % int(sprint)):
                continue
            ok = r["status"] == "ok"
            rows.append("\t".join(map(str, (path.parent.parent.name, r["role"], r["status"],
                                            ",".join(r["served"]) if ok else "-", claims if ok else "-",
                                            r.get("cost_usd_nominal", "-"), r["head"][:12]))))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return "\n".join(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--hook", action="store_true")
    group.add_argument("--transcript", type=Path)
    group.add_argument("--reviewers", type=int, metavar="SPRINT", help="show reviewer evidence by issue")
    args = p.parse_args()
    if args.reviewers is not None:
        print(reviewers(args.reviewers))
        return
    if args.hook:
        if not (log.DATA / "contributions").is_dir():
            print("{}")
            return
        try:
            event = json.load(sys.stdin)
            if event.get("transcript_path") and event.get("turn_id"):
                extract(Path(event["transcript_path"]), active=event["turn_id"], model=event.get("model"))
            print("{}")
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            print(json.dumps({"systemMessage": "Contribution run unavailable: " + type(exc).__name__}))
    else:
        print("%d run records" % len(extract(args.transcript)))


if __name__ == "__main__":
    main()
