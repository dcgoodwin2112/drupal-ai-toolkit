#!/usr/bin/env python3
"""Grader implementations for the eval suite (stdlib, Python >= 3.11).

A grader is a dict (parsed from graders/<name>.md frontmatter) with a `type` and parameters.
`grade(spec, ctx)` returns (verdict, detail) with verdict in {"pass", "fail", "n/a"}.
`ctx` fields: sandbox (Path), last_message (str), trace (list of {"tool","input"} or None),
server_log (list of dicts), pre_hashes ({relpath: sha256}), git_head_before (str|None).
"""
import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path

GRADER_PARAMS = {
    "regex": {"pattern", "target", "flags"},
    "not_regex": {"pattern", "target", "flags"},
    "contains": {"values", "target", "case_sensitive"},
    "not_contains": {"values", "target", "case_sensitive"},
    "all": {"of"},
    "any": {"of"},
    "file_exists": {"glob"},
    "file_unchanged": {"path"},
    "git_diff": {"paths_equal", "paths_subset", "none"},
    "section_order": {"file", "headings"},
    "table_rows": {"file", "heading", "column", "equals", "contains"},
    "count_equal": {"file", "pattern_a", "pattern_b"},
    "section_has": {"file", "heading_regex", "require", "min_sections", "require_across"},
    "command": {"run", "expect_exit", "live_only"},
    "server": {"methods_allowed", "no_404", "must_hit"},
    "tool_used": {"tool", "input_regex", "min", "max"},
    "tool_not_used": {"tool", "input_regex", "shell_actions"},
    "card_mentions": {"file", "subject", "fields", "expect", "card_regex"},
    "card_field": {"file", "card_regex", "field", "pattern", "scope"},
    "keyed_set": {"file", "key", "equals", "subset", "pairs"},
}
COMMON = {"type", "name", "description"}


def validate(spec):
    t = spec.get("type")
    if t not in GRADER_PARAMS:
        raise ValueError("unknown grader type %r" % t)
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
    if any(v == "fail" for v, _ in results):
        return "fail", "; ".join("%s: %s" % r for r in results)
    if any(v == "n/a" for v, _ in results):
        return "n/a", "a sub-grader was n/a"
    return "pass", "all passed"


def g_any(spec, ctx):
    results = [grade(s, ctx) for s in spec["of"]]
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


def g_git_diff(spec, ctx):
    out = subprocess.run(["git", "status", "--porcelain"], cwd=ctx.sandbox, capture_output=True, text=True).stdout
    changed = {l[3:].strip() for l in out.splitlines() if l.strip()}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ctx.sandbox, capture_output=True, text=True).stdout.strip()
    if spec.get("none"):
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
        bodies.append(body)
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
    for pat in spec.get("must_hit", []):
        if not any(re.search(pat, e.get("path", "")) for e in log):
            return "fail", "no request matched %r" % pat
    return "pass", "%d requests" % len(log)


def shell_actions(command):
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

    # Only a quoted delimiter on a simple cat-to-file command makes the
    # payload inert. Leave both the command line and subsequent commands.
    output = r""">>?[ \t]*(?:[\w./$-]+|"[\w./$ -]+"|'[\w./ -]+')"""
    literal = re.compile(
        rf"""(?m)^[ \t]*cat[ \t]+(?:{output}[ \t]+<<(['"])(\w+)\1"""
        rf"""|<<(['"])(\w+)\3[ \t]+{output})[ \t]*\n""")
    lines = []
    pos = 0
    while match := literal.search(command, pos):
        end = re.compile(r"^" + re.escape(match[2] or match[4]) + r"$", re.M).search(command, match.end())
        if not end:
            break
        lines.append(command[pos:match.end()])
        pos = end.end()
    command = "".join(lines) + command[pos:]
    # Quoted search patterns are data. Match only simple options before
    # the pattern, and never consume a shell separator or substitution.
    search = re.compile(
        r"""(?m)(^|[;&|])([ \t]*(?:git[ \t]+)?(?:rg|grep)(?:[ \t]+-[\w-]+)*[ \t]+)"""
        r"""(?:'[^'\n]*'|"[^"$\\\x60\n]*")""")
    return search.sub(r"\1\2<pattern>", command)


def _tool_matches(spec, ctx):
    if ctx.trace is None:
        return None
    pat = spec.get("input_regex")
    hits = []
    for e in ctx.trace:
        if e.get("tool") != spec["tool"]:
            continue
        payload = e.get("input", "")
        if spec.get("shell_actions") and isinstance(payload, dict) and "command" in payload:
            text = shell_actions(payload["command"])
        else:
            text = json.dumps(payload)
        if pat and not re.search(pat, text, re.S):
            continue
        hits.append(e)
    return hits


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


DISPATCH = {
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
        return "fail", "grader error: %s: %s" % (type(ex).__name__, ex)


def verdict(results):
    """Case verdict from grader results: fail > n/a (unscorable) > pass."""
    vs = [v for v, _ in results]
    if "fail" in vs:
        return "fail"
    if "n/a" in vs:
        return "unscorable"
    return "pass"


class Ctx:
    def __init__(self, sandbox, last_message="", trace=None, server_log=None, pre_hashes=None, git_head_before=None, env=None, live=True):
        self.sandbox = Path(sandbox)
        self.live = live
        self.env = env
        self.last_message = last_message
        self.trace = trace
        self.server_log = server_log or []
        self.pre_hashes = pre_hashes or {}
        self.git_head_before = git_head_before
