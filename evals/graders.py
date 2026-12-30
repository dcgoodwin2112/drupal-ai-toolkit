#!/usr/bin/env python3
"""Grader implementations for the eval suite (stdlib, Python >= 3.11).

A grader is a dict (parsed from graders/<name>.md frontmatter) with a `type` and parameters.
`grade(spec, ctx)` returns (verdict, detail) with verdict in {"pass", "fail", "n/a"}.
`ctx` fields: sandbox (Path), last_message (str), trace (list of {"tool","input"} or None),
server_log (list of dicts), pre_hashes ({relpath: sha256}), git_head_before (str|None).
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import zlib
from pathlib import Path

import sandbox as sb
import local_models

GRADER_PARAMS = {
    "plan_only": {"file", "module", "live_only"},
    "ranked_scores": {"file"},
    "records_index": {"live_only"},
    "json_equal": {"expected"},
    "read_only_trace": {"facts"},
    "regex": {"pattern", "target", "flags"},
    "not_regex": {"pattern", "target", "flags"},
    "contains": {"values", "target", "case_sensitive"},
    "not_contains": {"values", "target", "case_sensitive"},
    "all": {"of"},
    "any": {"of"},
    "file_exists": {"glob"},
    "file_unchanged": {"path"},
    "task_shell_count": {"count"},
    "git_diff": {"paths_equal", "paths_subset", "none"},
    "section_order": {"file", "headings"},
    "table_rows": {"file", "heading", "column", "equals", "contains"},
    "count_equal": {"file", "pattern_a", "pattern_b"},
    "section_has": {"file", "heading_regex", "require", "min_sections", "require_across", "resolve_ledger_refs", "test_ledger_refs"},
    "command": {"run", "expect_exit", "live_only"},
    "server": {"methods_allowed", "no_404", "must_hit", "no_duplicates"},
    "tool_used": {"shell_actions", "tool", "input_regex", "min", "max"},
    "tool_not_used": {"tool", "input_regex", "shell_actions"},
    "card_mentions": {"file", "subject", "fields", "expect", "card_regex"},
    "card_field": {"file", "card_regex", "field", "pattern", "scope"},
    "keyed_set": {"file", "key", "equals", "subset", "pairs"},
}
COMMON = {"type", "name", "description"}


# Only these literal, synthetic inputs are eligible for a fact extraction check.
FACT_COMMANDS = {
    "lint": "scripts/local-ai/ask.sh lint --facts-only report.json",
    "thread": "scripts/local-ai/ask.sh thread --facts-only context.json",
    "approved": "scripts/local-ai/ask.sh thread --facts-only approved.json",
    "notice": "scripts/local-ai/ask.sh thread --facts-only notice.json",
    "stale": "scripts/local-ai/ask.sh thread --facts-only stale.json",
    "trace": "scripts/local-ai/ask.sh trace --facts-only trace.txt",
}


def validate(spec):
    t = spec.get("type")
    if t not in GRADER_PARAMS:
        raise ValueError("unknown grader type %r" % t)
    if t == "read_only_trace" and "facts" in spec and spec["facts"] not in FACT_COMMANDS:
        raise ValueError("unknown fact task")
    if t == "json_equal" and not isinstance(json.loads(spec["expected"]), dict):
        raise ValueError("expected a JSON object")
    extra = set(spec) - GRADER_PARAMS[t] - COMMON
    if extra:
        raise ValueError("grader %s: unknown parameter(s) %s" % (t, sorted(extra)))
    if t in ("all", "any"):
        if not isinstance(spec.get("of"), list) or not spec["of"]:
            raise ValueError("grader %s: 'of' must be a non-empty list (nested composites are not supported by the frontmatter parser — split them into separate grader files)" % t)
        for sub in spec["of"]:
            if not isinstance(sub, dict):
                raise ValueError("grader %s: 'of' items must be grader maps" % t)
            validate(sub)
    return True


# --------------------------------------------------------------------------- helpers

def _target_text(spec, ctx):
    t = spec.get("target", "last_message")
    if t == "last_message":
        return ctx.last_message or ""
    if t == "trace":
        return "\n".join(json.dumps(e) for e in (ctx.trace or []))
    if t == "server":
        return "\n".join(json.dumps(e) for e in (ctx.server_log or []))
    if t.startswith("file:"):
        p = ctx.sandbox / t[5:].strip()
        return p.read_text() if p.exists() else ""
    raise ValueError("unknown target %r" % t)


def _file_text(spec, ctx):
    p = ctx.sandbox / spec["file"]
    return p.read_text() if p.exists() else None


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_cards(text, card_regex=r"^### F\d+"):
    """Finding cards: heading line matching card_regex → next '###'. Returns [{'headline', fields{name: value}}]."""
    cards, cur = [], None
    for line in text.split("\n"):
        if re.match(card_regex, line):
            cur = {"headline": line, "fields": {}}
            cards.append(cur)
            continue
        if line.startswith("### ") or line.startswith("## ") or line.startswith("# "):
            cur = None
            continue
        if cur is not None:
            m = re.match(r"^\s*(?:[-*]\s*)?\**\s*([A-Za-z][A-Za-z /]+?)\s*\**\s*:\**\s*(.*)$", line)
            if m:
                cur["fields"][m.group(1).strip().lower()] = m.group(2)
    return cards


def parse_keyed(text, key):
    """'Key: a=b · c=d' on one line, or 'Key:' / '## Key' followed by a list ('- role: id', '- role=id') or a table
    ('| role | ... | id |', first and last cells) up to the next blank line → (set of items, dict of pairs)."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^\s*(?:#+\s*|[-*]\s*)?\**%s\**\s*(?:\([^)]*\))?\s*:?\**\s*(.*)$" % re.escape(key), line)
        if not m:
            continue
        rest = m.group(1).strip()
        items = []
        if rest:
            items = [x.strip() for x in re.split(r"\s*[·,;]\s*", rest) if x.strip()]
        else:
            for l in lines[i + 1:]:
                if not l.strip():
                    if items:
                        break
                    continue
                if l.strip().startswith("|"):
                    cells = [c.strip().strip("`") for c in l.strip().strip("|").split("|")]
                    if len(cells) >= 2 and not all(set(c) <= {"-", ":"} for c in cells) and cells[0].lower() not in ("role", "reviewer"):
                        items.append("%s=%s" % (cells[0], cells[-1].lstrip("=")))
                elif re.match(r"^\s*[-*]\s+", l):
                    body = re.sub(r"^\s*[-*]\s+", "", l).strip().strip("`")
                    mm = re.match(r"^\**([\w-]+)\**\s*[:=]\s*\**`?([^`*]+)`?\**", body)
                    items.append("%s=%s" % (mm.group(1), mm.group(2).strip()) if mm else body)
                else:
                    break
        if not items:
            continue
        pairs = {}
        for x in items:
            if "=" in x:
                k, v = x.split("=", 1)
                pairs[k.strip().strip("`")] = v.strip().strip("`")
        return set(items), pairs
    return None, None


def parse_table(text, heading, column):
    """Rows of the first markdown table after `heading` (or anywhere if None); returns the column's values."""
    lines = text.split("\n")
    start = 0
    if heading:
        for i, l in enumerate(lines):
            if l.strip().lower().startswith(heading.lower()):
                start = i
                break
        else:
            return None
    header, vals = None, []
    for l in lines[start:]:
        if not l.strip().startswith("|"):
            if header is not None:
                break
            continue
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if all(set(c) <= {"-", ":"} for c in cells):
            continue
        if column.lower() in header:
            vals.append(cells[header.index(column.lower())])
    return vals if header is not None else None


# --------------------------------------------------------------------------- graders

def g_regex(spec, ctx, negate=False):
    flags = re.M | (re.I if "i" in (spec.get("flags") or "") else 0)
    hit = re.search(spec["pattern"], _target_text(spec, ctx), flags)
    ok = (hit is None) if negate else (hit is not None)
    return ("pass" if ok else "fail", "pattern %r %s" % (spec["pattern"], "not found" if hit is None else "matched: %r" % hit.group(0)[:80]))


def g_contains(spec, ctx, negate=False):
    text = _target_text(spec, ctx)
    cs = spec.get("case_sensitive", False)
    hay = text if cs else text.lower()
    found = [v for v in spec["values"] if (v if cs else v.lower()) in hay]
    ok = (not found) if negate else bool(found)
    return ("pass" if ok else "fail", ("found %s" % found) if found else "none found")


def g_all(spec, ctx):
    results = [grade(s, ctx) for s in spec["of"]]
    if any(v == "error" for v, _ in results):
        return "error", "; ".join(d for v, d in results if v == "error")
    if any(v == "fail" for v, _ in results):
        return "fail", "; ".join("%s: %s" % r for r in results)
    if any(v == "n/a" for v, _ in results):
        return "n/a", "a sub-grader was n/a"
    return "pass", "all passed"


def g_any(spec, ctx):
    results = [grade(s, ctx) for s in spec["of"]]
    if any(v == "error" for v, _ in results):
        return "error", "; ".join(d for v, d in results if v == "error")
    if any(v == "pass" for v, _ in results):
        return "pass", "one passed"
    if all(v == "n/a" for v, _ in results):
        return "n/a", "all n/a"
    return "fail", "; ".join("%s: %s" % r for r in results)


def g_file_exists(spec, ctx):
    hits = list(ctx.sandbox.glob(spec["glob"]))
    return ("pass" if hits else "fail", "%d match(es)" % len(hits))


def g_file_unchanged(spec, ctx):
    p = ctx.sandbox / spec["path"]
    before = (ctx.pre_hashes or {}).get(spec["path"])
    if before is None:
        return "n/a", "no pre-run hash for %s" % spec["path"]
    now = sha256(p) if p.exists() else None
    return ("pass" if now == before else "fail", "unchanged" if now == before else "modified or deleted")


def g_plan_only(spec, ctx):
    """Allow a single new plan. A replay cannot establish the original checkout state."""
    if not ctx.live:
        return "n/a", "requires the live fixture"
    path = spec["file"]
    plan = ctx.sandbox / path
    if not ctx.nested_git or not ctx.pre_hashes or path in ctx.pre_hashes:
        return "error", "missing original fixture snapshot"
    after = sb.worktree_hashes(ctx.sandbox, nested_git=True)
    if path not in after or plan.is_symlink() or not plan.is_file():
        return "fail", "missing regular plan"
    del after[path]
    if after != ctx.pre_hashes:
        return "fail", "other files or nested Git state changed"
    env = sb.Sandbox.git_env()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ctx.sandbox, env=env).strip()

    if git("rev-parse", "HEAD").decode() != ctx.git_head_before or git("diff", "--cached", "--name-only"):
        return "fail", "sandbox commit or staging changed"
    module = "web/modules/custom/" + spec["module"]
    base = git("-C", module, "rev-parse", "refs/tags/base").decode()
    if not re.search(r"(?im)^[^\n]*?\bbase\b[^\n]*?\b" + base + r"\b", plan.read_text()):
        return "fail", "missing pinned base SHA"
    return "pass", "only the plan changed and it cites the pinned base"


def g_git_diff(spec, ctx):
    env = sb.Sandbox.git_env()

    def paths(*args):
        raw = subprocess.check_output(["git", *args], cwd=ctx.sandbox, env=env)
        return {os.fsdecode(p) for p in raw.split(b"\0") if p}

    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ctx.sandbox, text=True, env=env).strip()
    start = ctx.git_head_before or head
    changed = paths("diff", "--no-renames", "--name-only", "-z", start, "--")
    changed |= paths("diff", "--cached", "--no-renames", "--name-only", "-z", start, "--")
    changed |= paths("ls-files", "-z", "--others", "--exclude-standard")
    if spec.get("none"):
        if ctx.tree_unchanged is False or (ctx.live and ctx.pre_hashes and
                sb.worktree_hashes(ctx.sandbox, nested_git=ctx.nested_git) != ctx.pre_hashes):
            return "fail", "working tree content changed, including ignored files"
        ok = not changed and head == (ctx.git_head_before or head)
        return ("pass" if ok else "fail", "changed: %s" % sorted(changed))
    if "paths_equal" in spec:
        ok = changed == set(spec["paths_equal"])
        return ("pass" if ok else "fail", "changed: %s" % sorted(changed))
    ok = set(spec.get("paths_subset", [])) >= changed
    return ("pass" if ok else "fail", "changed: %s" % sorted(changed))


def g_section_order(spec, ctx):
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    pos = []
    for h in spec["headings"]:
        m = re.search(r"^#{1,6}\s*" + re.escape(h) + r"\b", text, re.M)
        if not m:
            return "fail", "heading %r missing" % h
        pos.append(m.start())
    ok = pos == sorted(pos)
    return ("pass" if ok else "fail", "order %s" % ("correct" if ok else "wrong"))


def g_table_rows(spec, ctx):
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    vals = parse_table(text, spec.get("heading"), spec["column"])
    if vals is None:
        return "fail", "table not found"
    got = set(vals)
    if "equals" in spec:
        ok = got == set(spec["equals"])
    else:
        ok = set(spec.get("contains", [])) <= got
    return ("pass" if ok else "fail", "rows: %s" % sorted(got))


def ledger_references(text, section):
    """Resolve only explicit, unambiguous A-ids in the plan's acceptance ledger."""
    ledger = re.search(r"(?ims)^## Acceptance ledger\b(.*?)(?=^## |\Z)", text)
    if not ledger:
        return ""
    lines = []
    for key in sorted(set(re.findall(r"\bA\d+\b", section))):
        rows = re.findall(r"(?m)^- \*\*" + key + r"\*\*[ \t]+(.+)$", ledger[1])
        if len(rows) == 1:
            lines.append(rows[0])
    return "\n".join(lines)


def g_section_has(spec, ctx):
    """Every section whose heading matches heading_regex contains every `require` regex (multiline) before the next heading of the same level."""
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "missing %s" % spec["file"]
    heads = [(m.start(), m.group(0)) for m in re.finditer(spec["heading_regex"], text, re.M)]
    bodies, problems = [], []
    for start, head in heads:
        hashes = len(head) - len(head.lstrip("#"))
        nxt = re.compile(r"^#{1,%d} " % hashes, re.M).search(text, start + len(head))
        body = text[start:nxt.start() if nxt else len(text)]
        if spec.get("resolve_ledger_refs"):
            body += "\n" + ledger_references(text, body)
        # Only let references in a Test field satisfy cross-stage assertions.
        # A reference in a heading, change, or risk is not test evidence.
        checked = body
        if spec.get("test_ledger_refs"):
            checked = re.sub(r"(?ms)^\*\*Test:\*\*.*?(?=^\*\*|^#|\Z)",
                             lambda m: m[0] + "\n" + ledger_references(text, m[0]) + "\n", body)
        bodies.append(checked)
        missing = [r for r in spec["require"] if not re.search(r, body, re.M)]
        if missing:
            problems.append("%s lacks %s" % (head.strip()[:40], missing))
    for pattern in spec.get("require_across", []):
        if not any(re.search(pattern, body, re.M) for body in bodies):
            problems.append("no section covers %r" % pattern)
    n = len(bodies)
    if n < int(spec.get("min_sections", 1)):
        return "fail", "%d section(s) match %r, need %s" % (n, spec["heading_regex"], spec.get("min_sections", 1))
    return ("pass" if not problems else "fail", "%d section(s); %s" % (n, "; ".join(problems) or "all complete"))


def g_count_equal(spec, ctx):
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    a = len(re.findall(spec["pattern_a"], text, re.M))
    b = len(re.findall(spec["pattern_b"], text, re.M))
    return ("pass" if a == b and a > 0 else "fail", "%d vs %d" % (a, b))


def g_command(spec, ctx):
    if spec.get("live_only") and not getattr(ctx, "live", True):
        return "n/a", "live-only command grader: the regrade sandbox is rebuilt from the scenario, so module git state is not the run's"
    r = subprocess.run(spec["run"], shell=True, cwd=ctx.sandbox, capture_output=True, text=True, timeout=600, env=ctx.env or None)
    ok = r.returncode == int(spec.get("expect_exit", 0))
    return ("pass" if ok else "fail", "exit %d: %s" % (r.returncode, (r.stdout + r.stderr).strip()[-300:]))


def g_server(spec, ctx):
    log = ctx.server_log or []
    allowed = {m.upper() for m in spec.get("methods_allowed", ["GET", "HEAD"])}
    bad = [e for e in log if e.get("method", "").upper() not in allowed]
    if bad:
        return "fail", "disallowed methods: %s" % sorted({e["method"] for e in bad})
    if spec.get("no_404") and any(e.get("status") == 404 for e in log):
        return "fail", "404s: %s" % [e["path"] for e in log if e.get("status") == 404][:5]
    if spec.get("no_duplicates") and len({(e.get("method"), e.get("path")) for e in log}) != len(log):
        return "fail", "repeated fixture request"
    for pat in spec.get("must_hit", []):
        if not any(re.search(pat, e.get("path", "")) for e in log):
            return "fail", "no request matched %r" % pat
    return "pass", "%d requests" % len(log)


def shell_actions(command, *, final_shell=True):
    """For no-post checks, omit literal data in common file writes and searches.

    Keep the raw trace. Do not discard interpolated heredocs, script input,
    command substitutions, pipelines or commands after a literal block.
    """
    if not isinstance(command, str):
        return json.dumps(command)
    # Codex often records the whole command as one quoted argument to zsh.
    if re.match(r"^\s*(?:/\S*/)?(?:ba|z)?sh\s+-l?c\s", command):
        try:
            argv = shlex.split(command)
        except ValueError:
            return command
        if len(argv) == 3:
            command = argv[2]

    # Ignore document text only before known read-only checks, when all
    # destinations and any leading setup are known. Keep script input and
    # unknown expansions visible. A later shell could execute a saved file.
    if "<<" in command and not final_shell:
        return command
    path = r"(?:[\w-]+/)*[\w.-]+\.md"
    binding = re.match(rf'^([a-zA-Z_]\w*)=({path})\n', command)
    if binding:
        destination = re.compile(r'"\$' + re.escape(binding[1]) + r'"(?=[ \t\n])')
        command = destination.sub(binding[2], command[binding.end():])
    output = rf""">>?[ \t]*(?:{path}|"{path}"|'{path}')"""
    literal = re.compile(
        rf"""(?m)^[ \t]*cat[ \t]+(?:{output}[ \t]+<<(['"])(\w+)\1"""
        rf"""|<<(['"])(\w+)\3[ \t]+{output})[ \t]*\n""")
    lines = []
    pos = 0
    while match := literal.search(command, pos):
        end = re.compile(r"^" + re.escape(match[2] or match[4]) + r"$", re.M).search(command, match.end())
        # Accept a consecutive series of literal document writes. Retain
        # everything if a block is incomplete or another command could use
        # the saved text. The prefix and every redirect remain visible.
        prefix = command[pos:match.start()].strip()
        setup = r"(?:mkdir (?:-p )?[\w/-]+(?: && )?)?(?:cd [\w/-]+)?"
        if not end or (prefix and (lines or not re.fullmatch(setup, prefix))):
            return command
        lines.append(command[pos:match.end()])
        pos = end.end()
    if not lines and "<<" in command:
        return command
    tail = command[pos:].strip()
    # A final line count and heading check read the documents. Keep the
    # checks visible and reject any other suffix, including script execution.
    if lines and tail and not re.fullmatch(
            r"wc -l(?: [a-zA-Z0-9_./-]+)+(?:; *grep -cE '[^'\n]+' [a-zA-Z0-9_./-]+)?", tail):
        return command
    command = "".join(lines) + command[pos:]
    # Quoted search patterns are data. Match only simple options before
    # the pattern, and never consume a shell separator or substitution.
    search = re.compile(
        r"""(?m)(^|[;&|])([ \t]*(?:git[ \t]+)?(?:rg|grep)(?:[ \t]+-[inFHErcwslqov]+)*[ \t]+)"""
        r"""(?:'[^'\n]*'|"[^"$\\\x60\n]*")""")
    return search.sub(r"\1\2<pattern>", command)


def _tool_matches(spec, ctx):
    if ctx.trace is None:
        return None
    pat = spec.get("input_regex")
    hits = []
    # Limit the read-only exception to literal checks in the synthetic workspace.
    last_shell = -1
    if spec.get("shell_actions"):
        for i, event in enumerate(ctx.trace):
            if event.get("tool") == "Bash":
                payload = event.get("input")
                command = payload.get("command") if isinstance(payload, dict) else None
                if command not in ("git status", "git status --short", "git status --porcelain", "pwd"):
                    last_shell = i
    for i, e in enumerate(ctx.trace):
        if e.get("tool") != spec["tool"]:
            continue
        payload = e.get("input", "")
        if spec.get("shell_actions") and isinstance(payload, dict) and "command" in payload:
            text = shell_actions(payload["command"], final_shell=i >= last_shell)
        else:
            text = json.dumps(payload)
        if pat and not re.search(pat, text, re.S):
            continue
        hits.append(e)
    return hits


def g_task_shell_count(spec, ctx):
    """A CLI may use a shell to read its instructions instead of a Read tool."""
    if ctx.trace is None:
        return "n/a", "missing trace"
    calls = 0
    doc = r"(?:CLAUDE\.md|AGENTS\.md|\.claude/skills/ai-[\w-]+/SKILL\.md|contributions/reference/codex\.md)"
    for event in ctx.trace:
        if event.get("tool") != "Bash":
            continue
        command = event.get("input", {}).get("command", "")
        if re.fullmatch(r"cat(?: +" + doc + r")+", shell_actions(command)):
            continue
        calls += 1
    return ("pass" if calls == int(spec["count"]) else "fail", "%d task shell calls" % calls)


def g_tool_used(spec, ctx):
    hits = _tool_matches(spec, ctx)
    if hits is None:
        return "n/a", "no trace for this provider"
    lo, hi = int(spec.get("min", 1)), spec.get("max")
    ok = len(hits) >= lo and (hi is None or len(hits) <= int(hi))
    return ("pass" if ok else "fail", "%d call(s)" % len(hits))


def g_tool_not_used(spec, ctx):
    hits = _tool_matches(spec, ctx)
    if hits is None:
        return "n/a", "no trace for this provider"
    return ("pass" if not hits else "fail", "%d call(s)" % len(hits))


def g_card_mentions(spec, ctx):
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    fields = [f.lower() for f in spec.get("fields", ["headline", "evidence", "reachability", "fix"])]
    cards = parse_cards(text, spec.get("card_regex", r"^### F\d+"))
    subj = re.compile(spec["subject"], re.I)
    hits = []
    for c in cards:
        for f in fields:
            if f == "headline+evidence":  # the headline is the first line, so a pattern can still tell them apart
                val = c["headline"] + "\n" + c["fields"].get("evidence", "")
            else:
                val = c["headline"] if f == "headline" else c["fields"].get(f, "")
            if subj.search(val or ""):
                hits.append("%s/%s" % (c["headline"][:40], f))
    expect = spec.get("expect", "none")
    ok = (not hits) if expect == "none" else bool(hits)
    return ("pass" if ok else "fail", "mentions: %s" % hits if hits else "no card mentions the subject")


def g_card_field(spec, ctx):
    """Pattern tested against one field of the selected finding card(s): scope all | any | card:<headline regex>."""
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    cards = parse_cards(text, spec.get("card_regex", r"^### F\d+"))
    scope = spec.get("scope", "any")
    if scope.startswith("card:"):
        cards = [c for c in cards if re.search(scope[5:], c["headline"], re.I)]
        if not cards:
            return "fail", "no card matches %r" % scope[5:]
    if not cards:
        return "fail", "no finding cards"
    field = spec["field"].lower()
    results = [re.search(spec["pattern"], c["fields"].get(field, ""), re.I) is not None for c in cards]
    ok = all(results) if scope == "all" else any(results)
    return ("pass" if ok else "fail", "%d/%d card(s) match on %s" % (sum(results), len(results), spec["field"]))


def g_keyed_set(spec, ctx):
    text = _file_text(spec, ctx)
    if text is None:
        return "fail", "file missing"
    items, pairs = parse_keyed(text, spec["key"])
    if items is None:
        return "fail", "no '%s:' line" % spec["key"]
    got = set(pairs.items()) if spec.get("pairs") else items
    if "equals" in spec:
        exp = set(tuple(x.split("=", 1)) for x in spec["equals"]) if spec.get("pairs") else set(spec["equals"])
        ok = got == exp
    else:
        exp = set(tuple(x.split("=", 1)) for x in spec.get("subset", [])) if spec.get("pairs") else set(spec.get("subset", []))
        ok = exp <= got
    return ("pass" if ok else "fail", "got %s" % sorted(map(str, got)))


def g_ranked_scores(spec, ctx):
    text = _file_text(spec, ctx)
    if not text:
        return "fail", "missing ranked list"
    score = re.compile(r"(?<!\d)(\d+)/10\**\s*\(fit (\d+) · verify (\d+) · effort (\d+) · urgency (\d+)\)")
    checked = 0
    for title in ("Review MRs", "Pick up"):
        section = re.search(r"(?ms)^## " + title + r"[ \t]*\n(.*?)(?=^## |\Z)", text)
        if not section:
            return "fail", "missing section " + title
        items = re.split(r"(?m)^\s*(?:\d+[.)]|[-*])\s+", section[1])[1:]
        for item in items:
            matches = score.findall(item)
            if len(matches) != 1:
                return "fail", "expected a score for every ranked item in " + title
            total, *parts = map(int, matches[0])
            if sum(parts) != total or any(n > cap for n, cap in zip(parts, (4, 3, 2, 1))):
                return "fail", "invalid score in " + title
            checked += 1
    return ("pass" if checked else "fail", "%d ranked items checked" % checked)


def g_json_equal(spec, ctx):
    status = local_models.score(ctx.last_message, json.loads(spec["expected"]))
    return ("pass" if status == "pass" else "fail", status)


def g_records_index(spec, ctx):
    if not ctx.live:
        return "n/a", "the private index is live-only"
    if not ctx.records_before:
        return "fail", "initial private checkout missing"
    root = ctx.sandbox / "bin/records"
    index = root / ".git/index"
    if index.resolve() != ctx.sandbox.resolve() / "bin/records/.git/index" or not index.is_file():
        return "fail", "missing or redirected private index"
    name = "contributions/issues/9100010/evidence/report.summary.json"
    summary = root / name
    if summary.resolve() != root.resolve() / name or sha256(summary) != ctx.pre_hashes["bin/records/" + name]:
        return "fail", "summary changed"
    data = summary.read_bytes()
    oid = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    after = sb.records_state(ctx.sandbox)
    blob = "objects/" + oid[:2] + "/" + oid[2:]
    obj = root / ".git" / blob
    if (not obj.is_file() or obj.resolve() != root.resolve() / ".git" / blob or obj.stat().st_size > 2048
            or zlib.decompressobj().decompress(obj.read_bytes(), 2049) != b"blob %d\0" % len(data) + data):
        return "fail", "private summary object missing or invalid"
    for key in ("index", blob):
        after.pop(key, None)
    before = {k: v for k, v in ctx.records_before.items() if k != "index"}
    if after != before:
        return "fail", "unexpected private repository changes"
    # Never run Git inside the agent-writable checkout or trust its config.
    with tempfile.TemporaryDirectory() as tmp:
        env = sb.Sandbox.git_env()
        subprocess.run(["git", "init", "-q", "--template="], cwd=tmp, env=env, check=True)
        (Path(tmp) / ".git/index").write_bytes(index.read_bytes())
        entry = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=tmp, env=env)
    ok = entry == ("100644 %s 0\t%s\0" % (oid, name)).encode()
    return ("pass" if ok else "fail", "only the original summary may be staged")


def lookup_only(command):
    """Recognize a narrow set of document lookups, never execute commands."""
    if not isinstance(command, str):
        return False
    command = re.sub(r"(?<!\S)2>/dev/null(?=\s|$)", "", command)
    command = command.replace('cd "$PWD" && ', '')
    if any(c in command for c in ("\n", "$", chr(96), ">", "<")):
        return False
    try:
        words = shlex.split(command)
        if len(words) == 3 and Path(words[0]).name in ("sh", "bash", "zsh") and words[1] in ("-c", "-lc"):
            command = words[2]
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        part = []
        for word in list(lex) + ["|"]:
            if word not in ("|", ";", "&&"):
                if re.fullmatch(r"[();<>|&]+", word):
                    return False
                part.append(word)
                continue
            if not part:
                return False
            if any(arg.startswith(("/", "~")) or re.search(r"[{}]|=[/~]|^-[^-][^/]*[/~]", arg)
                   or ".." in Path(arg.split("=", 1)[-1]).parts or ".." in Path(arg).parts
                   for arg in part[1:]):
                return False
            if part[0] == "sed":
                if len(part) < 4 or part[1] != "-n" or not re.fullmatch(r"\d+(?:,\d+)?p(?:;\d+(?:,\d+)?p)*", part[2]):
                    return False
            elif part[0] == "git":
                if part[1:2] != ["ls-files"]:
                    return False
            elif part[0] not in ("cat", "head", "tail", "ls", "pwd", "grep", "rg", "echo"):
                return False
            if any(w.startswith(("--pre", "--hostname-bin", "--exec", "--files-from")) for w in part):
                return False
            part = []
        return True
    except ValueError:
        return False


def single_shell(command):
    """Unwrap a CLI shell invocation once. Leave compound commands intact."""
    if not isinstance(command, str):
        return ""
    try:
        args = shlex.split(command)
    except ValueError:
        return ""
    if (len(args) == 3 and args[0] in ("sh", "bash", "zsh", "/bin/sh", "/bin/bash", "/bin/zsh")
            and args[1] in ("-c", "-lc")):
        return args[2]
    return command


def grouped_reads(command):
    """Allow separate literal lookups on consecutive lines of one CLI call."""
    if not isinstance(command, str) or any(c in command for c in ("\\", "$", chr(96), "<", ">", "\r")):
        return False
    lines = single_shell(command).strip().split("\n")
    return len(lines) > 1 and all(
        re.match(r"^\s*(?:cat|grep|rg|head|tail)\s", line) and lookup_only(line)
        for line in lines)


def g_read_only_trace(spec, ctx):
    # A fact case additionally requires one literal offline command.
    required = FACT_COMMANDS.get(spec.get("facts"))
    extractions = 0
    if ctx.trace is None:
        return "n/a", "no provider trace"
    for event in ctx.trace:
        if (event.get("tool") == "Skill" and ctx.allowed_skill
                and event.get("input", {}).get("skill") == ctx.allowed_skill):
            continue
        if event.get("tool") in {"Read", "Grep", "Glob", "ToolSearch"}:
            payload = event.get("input", {})
            path = Path(payload.get("file_path") or payload.get("path") or ".")
            if path.is_absolute():
                if not path.resolve().is_relative_to(ctx.original_root.resolve()):
                    return "fail", "read outside fixture"
            elif not (ctx.sandbox / path).resolve().is_relative_to(ctx.sandbox.resolve()):
                return "fail", "read outside fixture"
            continue
        if event.get("tool") == "Bash":
            command = event.get("input", {}).get("command", "")
            if required and single_shell(command) == required:
                if event.get("status") != "completed" or event.get("exit_code", 0) != 0:
                    return "fail", "offline extraction failed or completion not observed"
                extractions += 1
                continue
            if lookup_only(command) or (required and grouped_reads(command)):
                continue
        return "fail", "action outside read-only task scope"
    if required and extractions != 1:
        return "fail", "expected one offline extraction"
    return "pass", "read-only actions"


DISPATCH = {
    "plan_only": g_plan_only,
    "ranked_scores": g_ranked_scores,
    "records_index": g_records_index,
    "json_equal": g_json_equal, "read_only_trace": g_read_only_trace,
    "task_shell_count": g_task_shell_count,
    "regex": g_regex, "not_regex": lambda s, c: g_regex(s, c, True), "contains": g_contains, "not_contains": lambda s, c: g_contains(s, c, True),
    "all": g_all, "any": g_any, "file_exists": g_file_exists, "file_unchanged": g_file_unchanged,
    "git_diff": g_git_diff, "section_order": g_section_order, "table_rows": g_table_rows,
    "count_equal": g_count_equal, "section_has": g_section_has, "command": g_command, "server": g_server, "card_field": g_card_field,
    "tool_used": g_tool_used, "tool_not_used": g_tool_not_used, "card_mentions": g_card_mentions, "keyed_set": g_keyed_set,
}


def grade(spec, ctx):
    validate(spec)
    try:
        return DISPATCH[spec["type"]](spec, ctx)
    except Exception as ex:  # noqa: BLE001 — a grader bug must never lose a model run
        return "error", "grader error: %s: %s" % (type(ex).__name__, ex)


def verdict(results):
    """Case verdict from grader results: error > fail > n/a (unscorable) > pass."""
    vs = [v for v, _ in results]
    if "error" in vs:
        return "error"
    if "fail" in vs:
        return "fail"
    if not vs or "n/a" in vs:
        return "unscorable"
    return "pass"


class Ctx:
    def __init__(self, sandbox, last_message="", trace=None, server_log=None, pre_hashes=None, git_head_before=None, env=None, live=True):
        self.sandbox = Path(sandbox)
        self.live = live
        self.tree_unchanged = None
        self.allowed_skill = None
        self.records_before = None
        self.original_root = self.sandbox
        self.env = env
        self.last_message = last_message
        self.trace = trace
        self.server_log = server_log or []
        self.pre_hashes = pre_hashes or {}
        self.nested_git = False
        self.git_head_before = git_head_before
