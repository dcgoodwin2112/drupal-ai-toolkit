#!/usr/bin/env python3
"""Skill run records from local Claude Code session transcripts.

  runlog.py extract <transcript.jsonl> [--out DIR]
  runlog.py scan [--since YYYY-MM-DD] [--out DIR]   every transcript of this project modified since the date
  runlog.py summarize --sprint NN [--out DIR]       one row per run, one per skill (live vs eval median turns)
  runlog.py summarize --sprint NN --by-item | --by-model   effort per ledger item | per (skill, model, effort)
  runlog.py summarize --sprint NN --drivers         served model, effort, subagents and nominal cost per review item
  runlog.py transcript <workspace-path>             the ~/.claude/projects dir that holds a workspace's transcripts
  runlog.py --hook                                  Stop hook: reads {"transcript_path": ...} on stdin, never fails

A record holds counts, timestamps, model ids and repo-relative paths only — no commands, prompt text or session ids —
and lives under contributions/runs/<year>-sprint-<NN>/<run-id>.json (gitignored, per machine). Model, effort and
subagent fields come from transcript fields that are an internal format (`message.model`, `requestedModel`, `effort`,
`<session>/subagents/agent-*.jsonl`): a missing field yields an empty value, never a guess.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys
from pathlib import Path

import data_dir

ROOT = data_dir.TOOLKIT
DATA = data_dir.resolve()
OUT = DATA / "contributions" / "runs"
SKILLS_DIR = ROOT / ".claude" / "skills"
TRACKED = ("ai-sprint-radar", "ai-contrib-review", "ai-contrib-build", "ai-contrib-log", "ai-sprint-retro")
REPORT_SKILLS = (*TRACKED, "ai-sprint-hours", "ai-contrib-plan")
SPRINT1_START = dt.date(2026, 1, 12)  # same anchor as contrib.py; only used before the first ledger header
MIN_TOOL_CALLS = 3
TOOLKIT_SHARE = 10  # at least 1 eval or toolkit test call in this many marks a turn as toolkit work; review turns had none (2026-12)
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SCHEMA = 3  # 2: whole-item records, cache writes split by TTL, copied fork history left out; 3: toolkit turns not charged to items
# Nominal API prices, USD per MTok: (input, output, cache read). Runs are subscription-billed, so this is a comparison unit
# across models, not spend. An id missing here makes the run's cost null. Checked 2026-12-25 against
# platform.claude.com/docs/en/about-claude/pricing (Haiku: prompts up to 100k tokens) and
# developers.openai.com/api/docs/pricing (standard tier, requests up to 272k input tokens).
PRICES = {"claude-fable-5-2": (8, 40, 0.20), "claude-fable-5-1": (10, 50, 0.25), "claude-fable-5": (10, 50, 1),
          "claude-opus-5-6": (4, 20, 0.20), "claude-opus-5-5": (4, 20, 0.20), "claude-opus-5": (5, 25, 0.50),
          "claude-sonnet-5-6": (2, 10, 0.10), "claude-sonnet-5-5": (2, 10, 0.10),
          "claude-haiku-5-5": (0.10, 0.50, 0.01), "gpt-6.3-astra": (8, 40, 0.40), "gpt-6.2-sol": (2, 10, 0.10),
          "gpt-6.1-sol": (2, 10, 0.10), "gpt-6-sol": (2, 10, 0.20)}
CACHE_WRITE, CACHE_WRITE_1H = 1.25, 2  # x input price; OpenAI's shortest-lived write is also 1.25
RESUME_GAP_S, RESUME_MIN_TOKENS = 3600, 50_000  # the main thread's cache lives one hour
EFFORT_RANK = {"low": 0, "medium": 1, "high": 2, "xhigh": 3, "max": 4}
WARN_SKILLS = ("ai-contrib-review", "ai-contrib-build")  # runs whose model or effort drift is worth a Stop-hook line
TOKEN_KEYS = (("input", "input_tokens"), ("output", "output_tokens"), ("cache_read", "cache_read_input_tokens"), ("cache_write", "cache_creation_input_tokens"),
              ("cache_write_1h", "ephemeral_1h_input_tokens"))  # the 1h part of cache_write, not an addition to it


# --------------------------------------------------------------------------- transcript reading

def read_records(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except ValueError:  # partial trailing line while the session is still writing
                continue
            if isinstance(o, dict):
                out.append(o)
    return out


def blocks(o):
    c = ((o.get("message") or {}).get("content"))
    return [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []


def is_human_prompt(o):
    if o.get("type") != "user" or o.get("isMeta") or o.get("isCompactSummary"):
        return False
    c = (o.get("message") or {}).get("content")
    if isinstance(c, str):
        return True
    return isinstance(c, list) and not any(b.get("type") == "tool_result" for b in blocks(o))


def prompt_kind(o):
    """interrupt | prompt | None. Task notifications, slash commands and shell echoes are also stored as user text."""
    if o.get("isSidechain") or not is_human_prompt(o):
        return None
    c = o["message"]["content"]
    text = (c if isinstance(c, str) else " ".join(b.get("text", "") for b in blocks(o))).lstrip()
    return "interrupt" if text.startswith("[Request interrupted") else None if text.startswith("<") else "prompt"


LOAD_RE = re.compile(r"Base directory for this skill:\s*\S*/\.claude/skills/([\w-]+)\s*$", re.M)
SKILL_FILE_RE = re.compile(r"\.claude/skills/([\w-]+)/SKILL\.md\b")


def record_marker(o):
    """(skill, is_load): the tracked skill a record marks. A load marker (the meta record Claude Code inserts on every
    invocation, or a Skill tool use) starts a new invocation; plain attribution only continues one."""
    if o.get("type") == "user" and o.get("isMeta"):
        c = (o.get("message") or {}).get("content")
        text = c if isinstance(c, str) else " ".join(b.get("text", "") for b in blocks(o) if b.get("type") == "text")
        m = LOAD_RE.search(text)
        return (m.group(1), True) if m and m.group(1) in TRACKED else (None, False)
    if o.get("type") != "assistant":
        return None, False
    for b in blocks(o):
        if b.get("type") != "tool_use":
            continue
        inp = b.get("input") or {}
        if not isinstance(inp, dict):
            continue
        if b.get("name") == "Skill" and inp.get("skill") in TRACKED:
            return inp["skill"], True
        # a headless session (claude -p in the evals) loads a skill by reading its file: no meta marker, no attribution
        m = SKILL_FILE_RE.search(str(inp.get("file_path") or inp.get("command") or ""))
        if m and m.group(1) in TRACKED:
            return m.group(1), True
    s = o.get("attributionSkill")
    return (s, False) if s in TRACKED else (None, False)


# --------------------------------------------------------------------------- segmentation

def subsegments(records):
    """[(skill|None, records, boundary)] — boundary ∈ prompt | split | reinvoke | compaction | start.

    A segment runs from one human prompt to the next; the first record marking a different tracked skill splits it,
    a load marker for the skill already in progress starts a new invocation (reinvoke), and a compaction summary is a
    hard boundary that closes whatever is open."""
    out, cur, skill, boundary, worked = [], [], None, "start", False
    for o in records:
        if is_human_prompt(o) or o.get("isCompactSummary"):
            if cur:
                out.append((skill, cur, boundary))
            cur, skill, boundary, worked = [o], None, ("compaction" if o.get("isCompactSummary") else "prompt"), False
            continue
        s, load = (None, False) if o.get("isSidechain") else record_marker(o)
        # a Skill tool use is followed by the meta load marker of the same invocation: only a marker after real work re-invokes
        if s and skill and (s != skill or (load and worked)):
            out.append((skill, cur, boundary))
            cur, skill, boundary, worked = [o], s, ("split" if s != skill else "reinvoke"), False
            continue
        if s and not skill:
            skill = s
        if o.get("type") == "assistant" and not o.get("isSidechain") and any(b.get("type") == "tool_use" and b.get("name") != "Skill" for b in blocks(o)):
            worked = True
        cur.append(o)
    if cur:
        out.append((skill, cur, boundary))
    return out


def runs(records):
    """Maximal sequences of consecutive subsegments attributed to one skill."""
    out, cur = [], None

    def close(truncated=None):
        nonlocal cur
        if cur:
            cur["truncated"] = truncated
            out.append(cur)
        cur = None

    for skill, recs, boundary in subsegments(records):
        if boundary == "compaction":
            close("compaction")
        if skill is None:
            if cur and prompt_kind(recs[0]) == "interrupt":
                cur["interruptions"] += 1
            close()
            continue
        fresh = boundary == "reinvoke" or any(record_marker(o)[1] for o in recs if not o.get("isSidechain"))  # a load marker = a new invocation
        if cur and cur["skill"] == skill and boundary == "prompt" and not fresh:
            cur["interruptions"] += 1  # the skill paused for input (checkpoint, hours prompt) and the same invocation went on
            cur["records"].extend(recs)
            continue
        close()
        cur = {"skill": skill, "records": list(recs), "interruptions": 0}
    if cur:
        last = [o for o in cur["records"] if o.get("type") == "assistant" and not o.get("isSidechain")]
        clean = bool(last) and (last[-1].get("message") or {}).get("stop_reason") == "end_turn"
        close(None if clean else "eof")
    return out


# --------------------------------------------------------------------------- record

def declared_budget(skill):
    """The skill's total call budget: the first '≤ N tool calls' under a `Call budget` heading (a whole-skill figure must come
    first there). None for skills that budget per phase in a bullet (review, build, radar) — their runs never "breach"."""
    f = SKILLS_DIR / skill / "SKILL.md"
    if not f.exists():
        return None
    m = re.search(r"^#+\s*Call budget.*?(?=^#|\Z)", f.read_text(), re.S | re.M)
    if not m:
        return None
    n = re.search(r"[≤<]=?\s*(\d+)\s*tool calls", m.group(0))
    return int(n.group(1)) if n else None


def records_root(root):
    """Explicit fixture roots bundle the ledger and toolkit in one directory."""
    return DATA if root == ROOT else root


def sprint_dir(day, root=ROOT):
    """Ledger whose header covers `day`; past the newest header, count 14-day sprints from its end."""
    last = None
    for f in sorted((records_root(root) / "contributions").glob("[0-9]*-sprint-*.md")):
        m = re.search(r"^# (\d{4})Sprint(\d+) — (\d{4}-\d{2}-\d{2}) → (\d{4}-\d{2}-\d{2})", f.read_text(), re.M)
        if not m:
            continue
        start, end = dt.date.fromisoformat(m.group(3)), dt.date.fromisoformat(m.group(4))
        if start <= day <= end:
            return f.stem
        if end < day:
            last = (int(m.group(2)), end)
    if last:
        n = ((day - last[1]).days - 1) // 14
        return "%d-sprint-%02d" % ((last[1] + dt.timedelta(days=1 + 14 * n)).year, last[0] + n + 1)
    if day.year != SPRINT1_START.year or day < SPRINT1_START:
        return "unknown-sprint"
    return "%d-sprint-%02d" % (day.year, (day - SPRINT1_START).days // 14 + 1)


# The folder was `reviews/` until 2026-12-01; older transcripts and run records carry that name.
ITEM_RE = re.compile(r"contributions/(?:issues|reviews)/(\d{7})\b")
FIXTURE_RE = re.compile(r"100\d{4}|9\d{6}")  # ids the evals and tests use; real issue ids start at 3
EVALS_RE = re.compile(r"(?:^|[\s\"'=(:]|drupal-ai-(?:toolkit|dev)/)evals/(?:run|sandbox|test_|cases|fixtures|baselines|static)")


def written(block, name):
    """The match of a file name pattern in what a tool call writes: a Write or Edit path, or in a shell command the
    target of a redirect, cp, mv, tee or Python open(…, "w")."""
    inp = block.get("input") or {}
    if block.get("name") in WRITE_TOOLS:
        return re.search(name + "$", str(inp.get("file_path") or ""))
    if block.get("name") != "Bash":
        return None
    path = r"""["']?[^\s|;&<>"']*""" + name
    return re.search(r"""(?:>|\btee(?:\s-a)?)\s*%s|\b(?:cp|mv)\s[^\n;|&]*%s(?=["']?\s*(?:[\n;|&]|$))|%s["']\s*,\s*["'][wxa]"""
                     % (path, name, name), str(inp.get("command") or ""))


POSTED, ROUND_FILE = r"posted-[\w$]+\.md", r"-round(\d+)\.md"


def saved_item(block, name):
    """The item whose folder a tool call writes to: the last one named up to the end of the write."""
    m = written(block, name)
    ids = ITEM_RE.findall(m.string[:m.end()]) if m else []
    return ids[-1] if ids else None


TOOLKIT_RE = re.compile(EVALS_RE.pattern + r"|scripts/contrib/test_")


def is_live(skill, items, evals=0, calls=0):
    """False for toolkit development: only fixture ids; or eval files with no real item, or in a quarter of the calls
    beside one. The retro may run evals."""
    real = [i for i in items or () if not FIXTURE_RE.fullmatch(i)]
    if items and not real:
        return False
    return skill == "ai-sprint-retro" or not evals or bool(real) and evals * 4 < calls


def repo_relative(p, root=ROOT):
    try:
        path = Path(p).resolve()
        records = records_root(root)
        return str(path.relative_to(records if path.is_relative_to(records) else root.resolve()))
    except (ValueError, OSError):
        return None


def usage_tokens(u):
    u = dict(u, **(u.get("cache_creation") or {}))
    return {k: int(u.get(src) or 0) for k, src in TOKEN_KEYS}


def message_id(o):
    return (o.get("message") or {}).get("id") or o.get("requestId") or o.get("uuid")


def model_usage(assistant):
    """Per-reply model facts from assistant records (one reply = one message id, however many content-block records):
    replies and tokens per served model, effort levels, model changes between consecutive replies, and replies whose
    `requestedModel` differs from the served `message.model` (a fallback)."""
    models, effort, by_model, seen = {}, {}, {}, set()
    switches, fallbacks, first, prev = 0, 0, None, None
    for o in assistant:
        m = o.get("message") or {}
        model = m.get("model")
        mid = message_id(o)
        if not model or model == "<synthetic>" or mid in seen:
            continue
        seen.add(mid)
        models[model] = models.get(model, 0) + 1
        level = o.get("effort") or o.get("perTurnEffort")
        if isinstance(level, dict):
            level = level.get("level")
        if level:
            effort[level] = effort.get(level, 0) + 1
        if prev and prev != model:
            switches += 1
        prev = model
        req = o.get("requestedModel")
        if req and req != model:
            fallbacks += 1
            first = first or {"requested": req, "served": model, "at": o.get("timestamp")}
        if isinstance(m.get("usage"), dict):
            t = by_model.setdefault(model, {k: 0 for k, _ in TOKEN_KEYS})
            for k, n in usage_tokens(m["usage"]).items():
                t[k] += n
    return {"models": models, "effort": effort, "tokens_by_model": by_model, "model_switches": switches,
            "fallbacks": fallbacks, "first_fallback": first}


def dominant(counts):
    return max(sorted(counts), key=lambda k: counts[k]) if counts else None


def nominal_cost(by_model):
    """USD at API list prices for a tokens-by-model map; None when a model has no price or no model was recorded."""
    if not by_model:
        return None
    total = 0.0
    for model, t in by_model.items():
        price = PRICES.get(model)
        if not price:
            return None
        hour = t.get("cache_write_1h", 0)
        write = (t["cache_write"] - hour) * CACHE_WRITE + hour * CACHE_WRITE_1H
        total += (t["input"] * price[0] + t["output"] * price[1] + t["cache_read"] * price[2] + write * price[0]) / 1e6
    return round(total, 2)


def load_subagents(transcript):
    """One summary per `<session>/subagents/agent-*.jsonl` next to a main transcript: the spawning tool-use id (from
    `.meta.json`), agent type, served model, replies, tokens and time span. Subagent turns are not in the main file."""
    d = Path(transcript).parent / Path(transcript).stem / "subagents"
    out = []
    if not d.is_dir():
        return out
    for f in sorted(d.glob("agent-*.jsonl")):
        try:
            recs = read_records(f)
            meta = json.loads(f.with_name(f.stem + ".meta.json").read_text()) if f.with_name(f.stem + ".meta.json").exists() else {}
        except (OSError, ValueError):
            continue
        u = model_usage([o for o in recs if o.get("type") == "assistant"])
        # attachments can carry the time a command was queued, minutes before the agent started
        stamps = [o["timestamp"] for o in recs if o.get("timestamp") and o.get("type") in ("user", "assistant")]
        if not u["models"] or not stamps:
            continue
        tokens = {k: sum(t[k] for t in u["tokens_by_model"].values()) for k, _ in TOKEN_KEYS}
        out.append({"tool_use_id": meta.get("toolUseId"), "agent_type": meta.get("agentType"), "model": dominant(u["models"]),
                    "replies": sum(u["models"].values()), "tokens": tokens, "cost_usd_nominal": nominal_cost(u["tokens_by_model"]),
                    "started": min(stamps), "ended": max(stamps)})
    return out


def build_record(run, session_id, root=ROOT, subagents=()):
    recs = [o for o in run["records"] if not o.get("isSidechain")]
    assistant = [o for o in recs if o.get("type") == "assistant"]
    tool_calls, files, items, seen_msgs, messages, tool_ids, evals = {}, [], {}, {}, 0, set(), 0
    tokens = {k: 0 for k, _ in TOKEN_KEYS}
    for o in assistant:
        # `claude -p` num_turns (what evals/run.py stores as turns) = assistant tool-call and text messages minus one,
        # calibrated on two eval transcripts (24 → 23, 12 → 11); thinking-only records do not count, request ids do not either
        if any(b.get("type") in ("tool_use", "text") for b in blocks(o)):
            messages += 1
        m = o.get("message") or {}
        mid = message_id(o)
        if mid not in seen_msgs and isinstance(m.get("usage"), dict):
            seen_msgs[mid] = True
            for k, n in usage_tokens(m["usage"]).items():
                tokens[k] += n
        for b in blocks(o):
            if b.get("type") != "tool_use":
                continue
            name = b.get("name") or "?"
            tool_ids.add(b.get("id"))
            tool_calls[name] = tool_calls.get(name, 0) + 1
            inp = b.get("input") or {}
            if name in WRITE_TOOLS and isinstance(inp, dict) and inp.get("file_path"):
                rel = repo_relative(inp["file_path"], root)
                if rel and rel not in files:
                    files.append(rel)
            raw = json.dumps(inp) if isinstance(inp, (dict, list)) else str(inp)
            evals += bool(EVALS_RE.search(raw))
            for iid in ITEM_RE.findall(raw):
                items[iid] = items.get(iid, 0) + 1
    stamps = [o["timestamp"] for o in run["records"] if o.get("timestamp")]
    first_uuid = next((o.get("uuid") for o in run["records"] if o.get("uuid")), "")
    observed = sum(tool_calls.values())
    declared = declared_budget(run["skill"])
    usage = model_usage(assistant)
    lo, hi = (min(stamps), max(stamps)) if stamps else ("", "")
    # a subagent belongs to the run that spawned it (tool-use id); one spawned by another subagent has no id here, so the time window decides
    subs = [{k: v for k, v in a.items() if k != "tool_use_id"} for a in subagents
            if a.get("tool_use_id") in tool_ids or (lo and lo <= a["started"] <= hi)]
    costs = [nominal_cost(usage["tokens_by_model"])] + [a["cost_usd_nominal"] for a in subs]
    return {"schema": SCHEMA, "live": is_live(run["skill"], items, evals, observed),
            "run_id": hashlib.sha256((session_id + first_uuid).encode()).hexdigest()[:12], "skill": run["skill"],
            "started": min(stamps) if stamps else None, "ended": max(stamps) if stamps else None, "truncated": run.get("truncated"),
            "turns": max(messages - 1, 0), "tool_calls": dict(sorted(tool_calls.items())),
            "subagent_records": sum(1 for o in run["records"] if o.get("isSidechain")),
            "files_written": files, "items_touched": items, "tokens": tokens, "interruptions": run["interruptions"],
            "model": dominant(usage["models"]), "models": usage["models"], "model_switches": usage["model_switches"],
            "fallbacks": usage["fallbacks"], "first_fallback": usage["first_fallback"], "effort": usage["effort"],
            "tokens_by_model": usage["tokens_by_model"], "subagents": subs,
            "cost_usd_nominal": None if any(c is None for c in costs) else round(sum(costs), 2),
            "budget": {"declared": declared, "observed": observed, "breach": bool(declared is not None and observed > declared)}}


def resume_rewrites(records):
    """message id → tokens, for main-thread replies that wrote most of their context to the cache again after a pause
    longer than the cache lifetime."""
    out, prev = {}, None
    for o in records:
        u = (o.get("message") or {}).get("usage")
        if o.get("isSidechain") or o.get("type") != "assistant" or not isinstance(u, dict) or not o.get("timestamp"):
            continue
        at, t = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")), usage_tokens(u)
        if prev and (at - prev).total_seconds() > RESUME_GAP_S and t["cache_write"] > max(RESUME_MIN_TOKENS, t["cache_read"]):
            out[message_id(o)] = t["cache_write"]
        prev = at
    return out


def last_stamp(records):
    return max((o["timestamp"] for o in records if o.get("timestamp")), default=None)


def toolkit_turns(records):
    """Indexes of the main-thread replies in turns that develop the toolkit: at least one tool call in TOOLKIT_SHARE
    touches the evals or the toolkit's own tests. A turn runs from one human prompt to the next. Reviews touch neither."""
    out, turn, calls, evals = set(), [], 0, 0
    for n, o in enumerate([*records, None]):
        if o is None or prompt_kind(o) == "prompt":
            if evals and evals * TOOLKIT_SHARE >= calls:
                out.update(turn)
            turn, calls, evals = [], 0, 0
        elif o.get("type") == "assistant" and not o.get("isSidechain"):
            turn.append(n)
            for b in blocks(o):
                if b.get("type") == "tool_use":
                    calls += 1
                    evals += bool(TOOLKIT_RE.search(json.dumps(b.get("input") or {})))
    return out


def item_records(records, session_id, subagents=(), copied=()):
    """One record per review item worked in a session, skill invocation or not: every main-thread reply is attributed
    to the `contributions/issues/<iid>/` its tool inputs name, and replies that name none inherit the last one.
    Replies inside another tracked skill's run (radar, log, retro) and in toolkit turns are left out, and so is what
    follows them until an item is named again. A heuristic: it answers "which model
    and effort did this item's work", not exact token accounting. Tool calls cover the whole item, so tier budgets are
    checked here, not on skill runs, which end at the next user message. `copied` holds the uuids of fork history that
    belongs to another transcript: it still says which item is current but is not counted. A prompt counts for the item
    worked next, unless other work came between, and an interruption for the item it stopped."""
    per, marks, cur, last, seen_ids = {}, [], None, None, {}
    prompts, stops, waiting, rewrites, toolkit = {}, {}, 0, resume_rewrites(records), toolkit_turns(records)
    snapshot, away, segs, turn = last_stamp(records), False, {}, 0
    for n, o in enumerate(records):
        kind = None if o.get("uuid") in copied else prompt_kind(o)
        if kind == "prompt":
            waiting, turn = 1 if away else waiting + 1, turn + 1
        elif kind and cur:
            stops[cur] = stops.get(cur, 0) + 1
        if o.get("isSidechain") or o.get("type") != "assistant":
            continue
        skill = o.get("attributionSkill")
        if n in toolkit or skill in TRACKED and skill not in WARN_SKILLS:
            if n not in toolkit:  # the logging skill often saves the posted text
                close_segment(o, segs, last, turn)
            cur, waiting, away = None, 0, True
            marks.append((o.get("timestamp") or "", None))
            continue
        found = {}
        for b in blocks(o):
            if b.get("type") == "tool_use":
                inp = b.get("input") or {}
                for iid in ITEM_RE.findall(json.dumps(inp) if isinstance(inp, (dict, list)) else str(inp)):
                    found[iid] = found.get(iid, 0) + 1
        if found:
            cur, away = dominant(found), False
        if cur is None or FIXTURE_RE.fullmatch(cur) or o.get("uuid") in copied:
            continue
        prompts[cur], waiting = prompts.get(cur, 0) + waiting, 0
        last = cur
        per.setdefault(cur, []).append(o)
        mine = segs.setdefault(cur, [])
        if not mine or mine[-1]["posted"] is not None and mine[-1]["posted"] < turn:
            mine.append({"recs": [], "posted": None, "round": None})
        seg = mine[-1]
        seg["recs"].append(o)
        marks.append((o.get("timestamp") or "", (cur, len(mine) - 1)))
        for b in blocks(o):
            if b.get("type") == "tool_use":
                seen_ids[b.get("id")] = (cur, len(mine) - 1)
                m = written(b, ROUND_FILE)
                if m and saved_item(b, ROUND_FILE) in (None, cur):
                    seg["round"] = max(seg["round"] or 0, int(re.search(ROUND_FILE, m.group(0)).group(1)))
        close_segment(o, segs, cur, turn)
    out = []
    for iid, recs in per.items():
        u = model_usage(recs)
        stamps = [o["timestamp"] for o in recs if o.get("timestamp")]
        subs, seg_subs = [], {}
        for a in subagents:
            owner = seen_ids.get(a.get("tool_use_id"))
            if owner is None:  # spawned by a subagent: the item current when it started
                before = [m for t, m in marks if t <= a["started"]]
                owner = before[-1] if before else None
            if owner and owner[0] == iid:
                seg_subs.setdefault(owner[1], []).append(a)
                subs.append({k: v for k, v in a.items() if k != "tool_use_id"})
        costs = [nominal_cost(u["tokens_by_model"])] + [a["cost_usd_nominal"] for a in subs]
        calls = [b.get("name") or "?" for o in recs for b in blocks(o) if b.get("type") == "tool_use"]
        messages = sum(any(b.get("type") in ("tool_use", "text") for b in blocks(o)) for o in recs)
        again = [rewrites[i] for i in {message_id(o) for o in recs} if i in rewrites]
        out.append({"schema": SCHEMA, "item": iid, "session": hashlib.sha256(session_id.encode()).hexdigest()[:12],
                    "started": min(stamps) if stamps else None, "ended": max(stamps) if stamps else None, "snapshot": snapshot,
                    "model": dominant(u["models"]), "models": u["models"], "model_switches": u["model_switches"],
                    "fallbacks": u["fallbacks"], "first_fallback": u["first_fallback"], "effort": u["effort"],
                    "skills": sorted({o["attributionSkill"] for o in recs if o.get("attributionSkill") in WARN_SKILLS}),
                    "turns": max(messages - 1, 0), "tool_calls": {n: calls.count(n) for n in sorted(set(calls))},
                    "tokens": {k: sum(t[k] for t in u["tokens_by_model"].values()) for k, _ in TOKEN_KEYS},
                    "prompts": prompts.get(iid, 0), "interruptions": stops.get(iid, 0),
                    "resume_rewrites": {"count": len(again), "tokens": sum(again)},
                    "tokens_by_model": u["tokens_by_model"], "subagents": subs,
                    "rounds": [segment(g, seg_subs.get(n, [])) for n, g in enumerate(segs[iid])],
                    "cost_usd_nominal": None if any(c is None for c in costs) else round(sum(costs), 2)})
    return out


def close_segment(o, segs, cur, turn):
    """Note the turn in which a reply saved a posted text; the next turn on that item starts a new segment."""
    for b in blocks(o):
        if b.get("type") == "tool_use" and written(b, POSTED):
            mine = segs.get(saved_item(b, POSTED) or cur)
            if mine and mine[-1]["posted"] is None:
                mine[-1]["posted"] = turn


def segment(seg, agents):
    """The work on an item up to and including the turn that saved a posted text, or after the last one."""
    recs = seg["recs"]
    tokens, stamps = model_usage(recs)["tokens_by_model"], [o["timestamp"] for o in recs if o.get("timestamp")]
    first = usage_tokens((recs[0].get("message") or {}).get("usage") or {})
    own, subs = nominal_cost(tokens), [a["cost_usd_nominal"] for a in agents]
    subs = None if None in subs else round(sum(subs), 2)
    return {"started": min(stamps, default=None), "ended": max(stamps, default=None), "posted": seg["posted"] is not None, "round_file": seg["round"],
            "tool_calls": sum(b.get("type") == "tool_use" for o in recs for b in blocks(o)),
            "start_context": first["input"] + first["cache_read"] + first["cache_write"],
            "agents": len(agents), "agents_usd": subs, "cost_usd": None if own is None or subs is None else round(own + subs, 2)}


def stale(existing, new):
    """True when the record on disk comes from a later transcript snapshot than the one being written (hook and scan may
    extract the same transcript concurrently): a later `ended`, or the same `ended` already recorded as complete."""
    if not existing or existing.get("schema", 1) < new.get("schema", 1):
        return False
    a, b = existing.get("ended") or "", new.get("ended") or ""
    return a > b or (a == b and existing.get("truncated") is None and new.get("truncated") is not None)


def write_items(out, session, snapshot, recs, root=ROOT):
    """Replace the item records of one session. A later scan can charge an item less, or not at all: the turn that
    named it turned out to be toolkit work. An older snapshot of the transcript changes nothing."""
    old = {}
    for f in out.glob("*/items/*-%s.json" % session):
        try:
            old[f] = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
    if any(r.get("schema", 1) >= SCHEMA and (r.get("snapshot") or "") > (snapshot or "") for r in old.values()):
        return
    paths = {out / sprint_dir(dt.date.fromisoformat(r["started"][:10]), root) / "items" / ("%s-%s.json" % (r["item"], session)): r for r in recs}
    for f in set(old) - set(paths):
        f.unlink(missing_ok=True)
    for path, rec in paths.items():
        write_atomic(path, rec, replace=True)


def write_atomic(path, data, replace=False):
    """Write under a per-directory lock through a uniquely named temp file; never let an older snapshot overwrite a newer record."""
    import fcntl
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.parent / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            existing = json.loads(path.read_text()) if path.exists() else None
        except ValueError:
            existing = None
        if not replace and stale(existing, data):
            return False
        fd, tmp = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=1) + "\n")
        os.replace(tmp, path)
    return True


def fork_copies(records, transcript):
    """uuids of the history a forked session copied from a transcript that still exists beside it."""
    path = Path(transcript)
    others = {o.get("sessionId") for o in records} - {None, path.stem}
    others = {s for s in others if path.with_name(s + ".jsonl").exists()}
    return {o.get("uuid") for o in records if o.get("sessionId") in others} - {None}


def extract(transcript, out=OUT, root=ROOT, items=None):
    """Write one record per skill run found in the transcript and one per review item worked; returns the run paths
    written. `items`, when a list, receives the item records."""
    records = read_records(transcript)
    session_id = next((o.get("sessionId") for o in records if o.get("sessionId")), Path(transcript).stem)
    written, subagents, copied = [], load_subagents(transcript), fork_copies(records, transcript)
    for run in runs([o for o in records if o.get("uuid") not in copied]):
        rec = build_record(run, session_id, root, subagents)
        if sum(rec["tool_calls"].values()) < MIN_TOOL_CALLS:
            continue
        day = dt.date.fromisoformat(rec["started"][:10]) if rec["started"] else dt.date.today()
        path = out / sprint_dir(day, root) / ("%s.json" % rec["run_id"])
        if write_atomic(path, rec):
            written.append(path)
    owner = Path(transcript).stem if copied else session_id
    recs = [r for r in item_records(records, owner, subagents, copied) if r["models"] and r["started"]]
    if items is not None:
        items.extend(recs)
    write_items(out, hashlib.sha256(owner.encode()).hexdigest()[:12], last_stamp(records), recs, root)
    return written


# --------------------------------------------------------------------------- locating transcripts

def encode_path(p):
    """Claude Code's project-directory name for a working directory (verified: '/' and other non-alphanumerics → '-')."""
    return re.sub(r"[^A-Za-z0-9-]", "-", str(p))


def transcript_dir(workspace=ROOT):
    return Path.home() / ".claude" / "projects" / encode_path(Path(workspace).resolve())


def scan(since=None, out=OUT, root=ROOT):
    d = transcript_dir(root)
    if not d.exists():
        return []
    cutoff = dt.datetime.combine(dt.date.fromisoformat(since), dt.time.min).timestamp() if since else 0
    written = []
    for f in sorted(d.glob("*.jsonl")):
        if f.stat().st_mtime >= cutoff:
            written.extend(extract(f, out, root))
    return written


# --------------------------------------------------------------------------- summary

def eval_medians(root=ROOT, provider="claude"):
    """skill → median with-arm turns from the provider baseline (case → skill by the cases directory)."""
    base = root / "evals" / "baselines" / (provider + ".json")
    if not base.exists():
        return {}
    case_skill = {c.name: c.parent.name for c in (root / "evals" / "cases").glob("*/*") if c.is_dir()}
    per = {}
    for r in json.loads(base.read_text()):
        if r.get("arm") == "with" and r.get("turns") is not None and r["case"] in case_skill:
            per.setdefault(case_skill[r["case"]], []).append(int(r["turns"]))
    return {k: statistics.median(v) for k, v in per.items()}


def load_records(sprint, out=OUT):
    dirs = [d for d in out.glob("*-sprint-%02d" % int(sprint))] if out.exists() else []
    recs = []
    for d in dirs:
        for f in sorted(d.glob("*.json")):
            recs.append(json.loads(f.read_text()))
    return dirs, recs


def counted(r):
    """Leave out toolkit development, also in records written before the `live` field."""
    return r.get("live", True) and is_live(r.get("skill"), r.get("items_touched")) and not FIXTURE_RE.fullmatch(r.get("item") or "")


def load_items(sprint, out=OUT):
    recs = [json.loads(f.read_text()) for d in out.glob("*-sprint-%02d" % int(sprint)) for f in sorted((d / "items").glob("*.json"))]
    return [r for r in recs if counted(r)]


def dominant_items(r):
    """The item(s) a run belongs to: the `contributions/issues/<iid>/` mentioned most across its tool inputs
    (`items_touched`, iid → count); ties share the run. A run that only reads another review's docs as an
    example mentions that item a few times and its own item many times, so it lands on its own. Older records
    without counts fall back to the written paths."""
    counts = r.get("items_touched") or {}
    if isinstance(counts, list):
        counts = {i: 1 for i in counts}
    for f in r.get("files_written") or []:
        m = ITEM_RE.search(f)
        if m and m.group(1) not in counts:
            counts[m.group(1)] = 1
    if not counts:
        return []
    top = max(counts.values())
    return sorted(i for i, c in counts.items() if c == top)


def client_columns(clients, client=None):
    if not clients or (len(clients) == 1 and "claude" in clients):
        return ""
    if "copilot" not in clients:
        return "\t" + (client or "client")
    if client is None:
        return "\tcount_coverage\tclient"
    coverage = "lower_bound" if client == "copilot" else "-"
    return f"\t{coverage}\t{client}"


def per_client(recs, render):
    """Keep legacy Claude-only tables intact. Never aggregate unlike client counters."""
    groups = {}
    for r in recs:
        groups.setdefault(r.get("client", "claude"), []).append(r)
    if not groups or set(groups) == {"claude"}:
        return render(recs)
    lines = []
    for client, records in sorted(groups.items()):
        header, *rows = render(records).splitlines()
        if not lines:
            lines.append(header + client_columns(groups))
        suffix = client_columns(groups, client)
        lines.extend(row + suffix for row in rows)
    return "\n".join(lines)


def by_item(recs, items=()):
    return per_client([*recs, *items], _by_item)


def observed_sum(records, value):
    values = [value(r) for r in records]
    return "-" if None in values else sum(values)


def subagent_output(record):
    agents = record.get("subagents", [])
    return None if agents is None else sum(int(a["tokens"]["output"]) for a in agents)


def _by_item(recs):
    """Agent effort per ledger item. Review and build work comes from the item records (scope `item`: all of the work,
    across user messages); an item with a record from before those held tool calls falls back to its skill runs (scope
    `run`: a lower bound). Other skills' runs count for the item their tool inputs name most (`dominant_items`): for each
    on a tie, as unattributed when they name none. Tokens are summed per item; span is first `started` to last `ended`
    in hours."""
    items, unattributed, whole = {}, {}, {}
    for r in recs:
        if "item" in r:
            whole.setdefault(r["item"], []).append(r)
    whole = {iid: rs for iid, rs in whole.items() if all("tool_calls" in r for r in rs)}
    for r in recs:
        if "item" in r:
            if r["item"] in whole:
                items.setdefault(r["item"], []).append(r)
            continue
        iids = dominant_items(r)
        if not iids:
            unattributed.setdefault(r["skill"], []).append(r)
            continue
        for iid in iids:
            if iid not in whole or r["skill"] not in WARN_SKILLS:
                items.setdefault(iid, []).append(r)

    def skills(rs):
        return ",".join(sorted({s for r in rs for s in ([r["skill"]] if r.get("skill") else r.get("skills") or [])})) or "-"

    def total(rs, k):
        return sum(int(r.get(k) or 0) for r in rs)

    def span_hours(rs):
        starts = [r["started"] for r in rs if r.get("started")]
        ends = [r.get("ended") or r.get("started") for r in rs if r.get("started")]
        if not starts:
            return 0.0
        fmt = "%Y-%m-%dT%H:%M:%S"
        a = dt.datetime.strptime(min(starts)[:19], fmt); b = dt.datetime.strptime(max(ends)[:19], fmt)
        return round((b - a).total_seconds() / 3600, 1)

    def tok(rs, k):
        return observed_sum(rs, lambda r: (r.get("tokens") or {}).get(k))

    def extra(rs):
        models = {}
        for r in rs:
            for m, n in (r.get("models") or {}).items():
                models[m] = models.get(m, 0) + n
        costs = [r.get("cost_usd_nominal") for r in rs]
        sub_out = observed_sum(rs, subagent_output)
        known = [r for r in rs if "resume_rewrites" in r]
        prompts, again = (total(known, "prompts"), sum(r["resume_rewrites"]["count"] for r in known)) if known else ("-", "-")
        return "%s\t%s\t%s\t%s\t%s\t%s" % (dominant(models) or "-", sub_out, "-" if any(c is None for c in costs) else "%.2f" % sum(costs),
                                           prompts, observed_sum(rs, lambda r: r.get("interruptions")), again)

    lines = ["item\truns\tskills\tturns\ttool_calls\ttokens_in\ttokens_out\tcache_read\tspan_h\tfirst\tlast\tmodel\tsubagent_out\tcost_usd\tprompts\tinterruptions\tresume_rewrites\tscope"]
    for iid in sorted(items, key=lambda i: min(r.get("started") or "" for r in items[i])):
        rs = items[iid]
        lines.append("%s\t%d\t%s\t%d\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t" % (
            iid, len(rs), skills(rs), sum(r["turns"] for r in rs),
            sum(sum(r["tool_calls"].values()) for r in rs), tok(rs, "input"), tok(rs, "output"), tok(rs, "cache_read"),
            span_hours(rs), (min(r.get("started") or "" for r in rs) or "")[:16], (max(r.get("ended") or r.get("started") or "" for r in rs) or "")[:16]) + extra(rs) + ("\titem" if iid in whole else "\trun"))
    for skill in REPORT_SKILLS:
        rs = unattributed.get(skill)
        if rs:
            lines.append("(unattributed)\t%d\t%s\t%d\t%d\t%s\t%s\t%s\t%s\t-\t-\t" % (
                len(rs), skill, sum(r["turns"] for r in rs), sum(sum(r["tool_calls"].values()) for r in rs),
                tok(rs, "input"), tok(rs, "output"), tok(rs, "cache_read"), span_hours(rs)) + extra(rs) + "\trun")
    return "\n".join(lines)


def posted_days(issues, iid):
    """round → day posted, from the item's findings.json."""
    try:
        rounds = json.loads((issues / iid / "findings.json").read_text())["rounds"]
        return {int(r["round"]): r["posted"] for r in rounds if r.get("posted")}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def number_rounds(segments, known):
    """[(round, kind, segment)] in time order; kind is first, re-review or after (work after a post that starts no new
    round). A new round needs a sign: a `-round<N>.md` file written, or a post for a round that findings.json lists."""
    out, done = [], 0
    for seg in sorted(segments, key=lambda g: g["started"] or ""):
        done = max([done, *(n for n, day in known.items() if day < (seg["started"] or "")[:10])])
        if (seg["round_file"] or 0) > done:
            n = seg["round_file"]
        elif not done or seg["posted"] and done + 1 in known:
            n = done + 1
        else:
            out.append((done, "after", seg))
            continue
        out.append((n, "first" if n == 1 else "re-review", seg))
        if seg["posted"]:
            done = n
    return out


def by_round(sprint, out=OUT, issues=None):
    """Cost of each review round worked in a sprint, then totals per kind, with rounds never posted on their own line. Claude Code records only: other clients have
    no cost here. `start_ctx` is the context the round's first reply already carried."""
    issues, tag = issues or DATA / "contributions" / "issues", "-sprint-%02d" % int(sprint)
    segments, here = {}, set()
    for f in out.glob("*-sprint-*/items/*.json"):
        r = json.loads(f.read_text())
        if counted(r) and r.get("rounds"):
            segments.setdefault(r["item"], []).extend(dict(g, sprint=f.parts[-3]) for g in r["rounds"])
            here |= {r["item"]} if f.parts[-3].endswith(tag) else set()
    rows = {}
    for iid in here:
        for n, kind, g in number_rounds(segments[iid], posted_days(issues, iid)):
            if g["sprint"].endswith(tag):
                rows.setdefault((iid, n, kind), []).append(g)
    if not rows:
        return "0 review rounds for sprint %s under %s" % (sprint, out)

    def usd(gs, k="cost_usd"):
        return None if any(g[k] is None for g in gs) else sum(g[k] for g in gs)

    show = lambda v: "-" if v is None else "%.2f" % v
    lines, kinds = ["item\tround\tkind\tposted\ttool_calls\tstart_ctx\tagents\tagents_usd\tcost_usd\tfirst\tlast"], {}
    for (iid, n, kind), gs in sorted(rows.items(), key=lambda kv: kv[1][0]["started"] or ""):
        kinds.setdefault(kind if kind == "after" or any(g["posted"] for g in gs) else "not posted", []).append(usd(gs))
        lines.append("%s\t%d\t%s\t%s\t%d\t%d\t%d\t%s\t%s\t%s\t%s" % (
            iid, n, kind, "-" if kind == "after" else "yes" if any(g["posted"] for g in gs) else "no", sum(g["tool_calls"] for g in gs), gs[0]["start_context"],
            sum(g["agents"] for g in gs), show(usd(gs, "agents_usd")), show(usd(gs)), (gs[0]["started"] or "")[:16], (gs[-1]["ended"] or "")[:16]))
    priced = {k: [c for c in v if c is not None] for k, v in kinds.items()}
    total = sum(map(sum, priced.values()))
    lines += ["", "kind\trounds\tmedian_usd\ttotal_usd\tshare"]
    for kind in ("first", "re-review", "after", "not posted"):
        v = priced.get(kind)
        if v:
            lines.append("%s\t%d\t%.2f\t%.2f\t%.0f%%" % (kind, len(v), statistics.median(v), sum(v), 100 * sum(v) / total if total else 0))
    return "\n".join(lines)


def effort_label(r):
    """`high`, or `medium+high` when a run mixed levels; `-` for records written before the field existed."""
    return "+".join(sorted(r.get("effort") or {}, key=lambda k: EFFORT_RANK.get(k, 9))) or "-"


def by_model(recs):
    """Runs, turns, tokens and nominal cost per (skill, served model, effort): the driver comparison table."""
    return per_client(recs, _by_model)


def _by_model(recs):
    groups = {}
    for r in recs:
        if r.get("truncated") != "eof":
            groups.setdefault((r["skill"], r.get("model") or "-", effort_label(r)), []).append(r)
    lines = ["skill\tmodel\teffort\truns\tmedian_turns\ttokens_out\tcache_read\tsubagents\tsubagent_out\tfallbacks\tcost_usd"]
    for (skill, model, effort) in sorted(groups):
        rs = groups[(skill, model, effort)]
        costs = [r.get("cost_usd_nominal") for r in rs]
        lines.append("%s\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s" % (
            skill, model, effort, len(rs), statistics.median(r["turns"] for r in rs),
            observed_sum(rs, lambda r: (r.get("tokens") or {}).get("output")),
            observed_sum(rs, lambda r: (r.get("tokens") or {}).get("cache_read")),
            observed_sum(rs, lambda r: len(r.get("subagents", [])) if r.get("subagents", []) is not None else None),
            observed_sum(rs, subagent_output),
            observed_sum(rs, lambda r: r.get("fallbacks", 0)), "-" if any(c is None for c in costs) else "%.2f" % sum(costs)))
    return "\n".join(lines)


def drivers(sprint, out=OUT):
    """Per review item, over every session that worked it: the driver (model with most main-thread replies), all served
    models, effort, subagents by model, fallbacks and nominal cost. Reads `<sprint>/items/*.json`."""
    recs = load_items(sprint, out)
    if not recs:
        return "0 item records for sprint %s under %s" % (sprint, out)
    return per_client(recs, _drivers)


def _drivers(recs):
    per = {}
    for r in recs:
        per.setdefault(r["item"], []).append(r)

    def merged(rs, key):
        tot = {}
        for r in rs:
            for k, n in (r.get(key) or {}).items():
                tot[k] = tot.get(k, 0) + n
        return tot

    lines = ["item\tdriver\tmodels\teffort\tsessions\ttokens_out\tcache_read\tsubagents\tfallbacks\tcost_usd\tfirst"]
    for iid in sorted(per, key=lambda i: min(r["started"] for r in per[i])):
        rs = per[iid]
        models, subs = merged(rs, "models"), {}
        for a in (a for r in rs for a in r["subagents"]):
            subs[a["model"]] = subs.get(a["model"], 0) + 1
        tok = lambda k: sum(t[k] for r in rs for t in r["tokens_by_model"].values())
        costs = [r["cost_usd_nominal"] for r in rs]
        lines.append("%s\t%s\t%s\t%s\t%d\t%d\t%d\t%s\t%d\t%s\t%s" % (
            iid, dominant(models), ",".join("%s x%d" % kv for kv in sorted(models.items())), effort_label({"effort": merged(rs, "effort")}),
            len({r.get("session") or i for i, r in enumerate(rs)}), tok("output"), tok("cache_read"), ",".join("%s x%d" % kv for kv in sorted(subs.items())) or "-",
            sum(r["fallbacks"] for r in rs), "-" if any(c is None for c in costs) else "%.2f" % sum(costs), min(r["started"] for r in rs)[:10]))
    return "\n".join(lines)


def summarize(sprint, out=OUT, root=ROOT, items=False, models=False):
    dirs, recs = load_records(sprint, out)
    found, recs = len(recs), [r for r in recs if counted(r)]
    whole = load_items(sprint, out) if items else []
    if items or models:
        return (by_item(recs, whole) if items else by_model(recs)) if recs or whole else "0 run records for sprint %s under %s" % (sprint, out)
    lines = []
    if not recs:
        lines.append("0 run records for sprint %s under %s (%s)" % (
            sprint, out, "%d not live: toolkit development" % found if found else "hook missing, or no skill run on this machine"))
        return "\n".join(lines)
    # a run still writing (typically the retro itself, scanned mid-run) is listed but kept out of the medians
    done = [r for r in recs if r.get("truncated") != "eof"]
    lines.append("records\t%d\tin_progress\t%d\tcompaction_truncated\t%d\tnot_live\t%d\tdir\t%s" % (len(recs), len(recs) - len(done), sum(1 for r in recs if r.get("truncated") == "compaction"), found - len(recs), ", ".join(d.name for d in dirs)))
    run_clients = {r.get("client", "claude") for r in recs}
    lines.append("run_id\tskill\tstarted\tturns\ttool_calls\tbreach\tinterruptions\ttruncated\tmodel\teffort\tfallbacks" + client_columns(run_clients))
    for r in sorted(recs, key=lambda r: r.get("started") or ""):
        lines.append("%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s" % (r["run_id"], r["skill"], r.get("started"), r["turns"], sum(r["tool_calls"].values()),
                                                                   "yes" if r["budget"]["breach"] else "no", "-" if r["interruptions"] is None else r["interruptions"], r.get("truncated") or "-",
                                                                   r.get("model") or "-", effort_label(r), "-" if r.get("fallbacks") is None else r["fallbacks"]) + client_columns(run_clients, r.get("client", "claude")))
    clients = sorted({r.get("client", "claude") for r in done} or {"claude"})
    for client in clients:
        ev = eval_medians(root, client)
        if clients != ["claude"]:
            lines.append("client\t" + client)
        lines.append("skill\truns\tlive_median_turns\teval_median_turns\tbreaches\tinterruptions")
        for skill in REPORT_SKILLS:
            rs = [r for r in done if r["skill"] == skill and r.get("client", "claude") == client]
            if not rs:
                continue
            lines.append("%s\t%d\t%s\t%s\t%d\t%s" % (skill, len(rs), statistics.median(r["turns"] for r in rs), ev.get(skill, "-"),
                                                    sum(1 for r in rs if r["budget"]["breach"]), observed_sum(rs, lambda r: r["interruptions"])))
    return "\n".join(lines)


# --------------------------------------------------------------------------- cli

def drift(rec, hook_effort=None):
    """Reasons a review or build run's model or effort deserves a line: a fallback, a model change, or effort below high."""
    if rec.get("skill") not in WARN_SKILLS and "item" not in rec:
        return []
    why = []
    if rec.get("fallbacks"):
        f = rec.get("first_fallback") or {}
        why.append("%d reply(ies) served by %s instead of %s" % (rec["fallbacks"], f.get("served"), f.get("requested")))
    if rec.get("model_switches"):
        why.append("model changed mid-run (%s)" % ", ".join("%s x%d" % kv for kv in sorted((rec.get("models") or {}).items())))
    levels = list(rec.get("effort") or ([hook_effort] if hook_effort else []))
    low = sorted({e for e in levels if EFFORT_RANK.get(e, 9) < EFFORT_RANK["high"]}, key=EFFORT_RANK.get)
    if low:
        why.append("effort %s, not high" % "+".join(low))
    return why


def warn_once(recs, out=OUT, hook_effort=None):
    """One systemMessage per (run or item, reasons): the Stop hook fires every turn, the warning must not."""
    seen_file = out / ".warned"
    seen = set(seen_file.read_text().split("\n")) if seen_file.exists() else set()
    msgs = []
    for rec in recs:
        why = drift(rec, hook_effort)
        label = "review item %s" % rec["item"] if "item" in rec else "%s run %s" % (rec["skill"], rec["run_id"])
        key = "%s:%s" % (rec.get("item") or rec["run_id"], "|".join(why))
        if why and key not in seen:
            seen.add(key)
            msgs.append("%s (%s): %s" % (label, rec.get("model"), "; ".join(why)))
    if msgs:
        seen_file.parent.mkdir(parents=True, exist_ok=True)
        seen_file.write_text("\n".join(sorted(s for s in seen if s)) + "\n")
    return msgs


def hook_main(out=OUT):
    try:
        data = json.loads(sys.stdin.read() or "{}")
        tp = data.get("transcript_path")
        if tp and Path(tp).exists():
            level = data.get("effort")
            items = []
            runs_written = [json.loads(p.read_text()) for p in extract(Path(tp), out, items=items)]
            # an item record covers its skill runs: warn per item, and per run only when the session touched no item
            msgs = warn_once(items or runs_written, out, level.get("level") if isinstance(level, dict) else level)
            if msgs:
                print(json.dumps({"systemMessage": "runlog: " + " · ".join(msgs) + " — name the served model and effort in the ledger and statement"}))
    except Exception as ex:  # noqa: BLE001 — a hook must never block the session
        print("runlog: %s: %s" % (type(ex).__name__, ex), file=sys.stderr)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hook", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    e = sub.add_parser("extract"); e.add_argument("transcript"); e.add_argument("--out", default=str(OUT))
    s = sub.add_parser("scan"); s.add_argument("--since"); s.add_argument("--out", default=str(OUT))
    m = sub.add_parser("summarize"); m.add_argument("--sprint", required=True); m.add_argument("--out", default=str(OUT))
    m.add_argument("--by-item", action="store_true", help="agent effort per ledger item (whole item, across user messages)")
    m.add_argument("--by-model", action="store_true", help="runs, turns, tokens and nominal cost per (skill, served model, effort)")
    m.add_argument("--drivers", action="store_true", help="served model, effort, subagents and nominal cost per review item, skill run or not")
    m.add_argument("--by-round", action="store_true", help="nominal cost per review round (first, re-review, after posting), with totals")
    t = sub.add_parser("transcript"); t.add_argument("workspace")
    a = ap.parse_args(argv)
    if a.hook:
        return hook_main() if (DATA / "contributions").is_dir() else 0
    if a.cmd == "extract":
        for p in extract(Path(a.transcript), Path(a.out)):
            print(p)
    elif a.cmd == "scan":
        w = scan(a.since, Path(a.out))
        print("%d record(s) written" % len(w))
    elif a.cmd == "summarize":
        print(by_round(a.sprint, Path(a.out)) if a.by_round else drivers(a.sprint, Path(a.out)) if a.drivers else summarize(a.sprint, Path(a.out), items=a.by_item, models=a.by_model))
    elif a.cmd == "transcript":
        print(transcript_dir(a.workspace))
    else:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
