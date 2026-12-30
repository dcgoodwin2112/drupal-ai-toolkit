#!/usr/bin/env python3
"""Contributions ledger tooling (see contributions/README.md).

  contrib.py harvest [--since DATE] [--count | --hook | --json]
  contrib.py refresh [LEDGER ...]
  contrib.py hours [--sprint NN] [--tz ZONE]

Python >= 3.11, stdlib only. Anonymous API for events/issues/MRs; `glab` (if authenticated) for note bodies.
Dates are the UTC day of the GitLab event.
"""
import argparse
from contextlib import ExitStack
import datetime as dt
import errno
import fnmatch
from functools import cache
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

import data_dir

ROOT = data_dir.resolve()
CONTRIB = ROOT / "contributions"
README = data_dir.TOOLKIT / "contributions/README.md"
EXPERTISE = ROOT / "profile/expertise.md"
CACHE = ROOT / ".cache"
API = os.environ.get("DRUPALCODE_API", "https://git.drupalcode.org/api/v4").rstrip("/")  # evals point this at a fixture server
HOST = urllib.parse.urlsplit(API).hostname or "git.drupalcode.org"
NO_GLAB = os.environ.get("CONTRIB_GLAB", "1") == "0"  # CONTRIB_GLAB=0: never invoke glab; authed reads go to $API
SPRINT1_START = dt.date(2026, 1, 12)  # 2026SprintNN anchor, used only when no earlier ledger has a header
FIRST_SPRINT = {2026: 1, 2027: 25}  # first sprint number of each label year; numbering runs on across years
SPRINT_LABEL_RE = re.compile(r"^\d{4}Sprint(\d+)$")
HEADER_RE = re.compile(r"^# (\d{4})Sprint(\d+) — (\d{4}-\d{2}-\d{2}) → (\d{4}-\d{2}-\d{2})", re.M)
TODAY = os.environ.get("CONTRIB_TODAY") or dt.date.today().isoformat()  # injectable UTC clock for evals
TIMEOUT = 30  # seconds per request; hook mode lowers it
TERMINAL = {"merged", "fixed", "postponed", "closed"}

# --------------------------------------------------------------------------- http


def _retry_after(headers):
    raw = (headers.get("Retry-After") or "5").strip()
    secs = int(raw) if raw.isdigit() else 5
    return min(secs, TIMEOUT)


def _run_glab(*args):
    """Stop the command on a crashed or hung child, not just the current item."""
    executable = shutil.which("glab")
    if not executable:
        raise FileNotFoundError("glab not found on PATH")
    darwin = sys.platform == "darwin"
    with ExitStack() as restore:
        if darwin:
            # After urllib uses macOS networking, fork can crash before exec.
            # An absolute path and close_fds=False let CPython use posix_spawn.
            # Protect descriptors inherited from the caller (e.g. hook pipes).
            for name in os.listdir("/dev/fd"):
                fd = int(name)
                if fd <= 2:
                    continue
                try:
                    if os.get_inheritable(fd):
                        os.set_inheritable(fd, False)
                        restore.callback(os.set_inheritable, fd, True)
                except OSError as exc:
                    if exc.errno != errno.EBADF:  # listdir's own fd is already closed.
                        raise
        try:
            result = subprocess.run(
                [os.path.abspath(executable), *args], capture_output=True, text=True,
                env=dict(os.environ, GITLAB_HOST=HOST), stdin=subprocess.DEVNULL,
                close_fds=not darwin, timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            sys.exit(f"glab {args[0]} timed out after {TIMEOUT}s; stopping")
    if result.returncode < 0:
        sys.exit(f"glab {args[0]} subprocess terminated by signal {-result.returncode}; stopping")
    return result


def _get(path, params=None, headers_out=None, auth=False):
    url = API + "/" + path
    if params:
        url += ("&" if "?" in path else "?") + urllib.parse.urlencode(params)
    if auth and not NO_GLAB:
        out = _run_glab("api", url[len(API) + 1:])
        if out.returncode != 0:
            raise RuntimeError(f"glab api failed (exit {out.returncode}): {out.stderr.strip()[:200]}")
        return json.loads(out.stdout)
    for attempt in range(2):
        req = urllib.request.Request(url, headers={"User-Agent": "contrib.py"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if headers_out is not None:
                    headers_out.update({k.lower(): v for k, v in r.headers.items()})
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(_retry_after(e.headers))
                continue
            raise
    return None


def _paged(path, params, max_pages=10):
    items, page = [], 1
    while page and page <= max_pages:
        hdr = {}
        chunk = _get(path, dict(params, per_page=100, page=page), hdr)
        items.extend(chunk or [])
        page = int(hdr.get("x-next-page") or 0)
    return items


def glab_ok():
    if NO_GLAB:
        return False
    try:
        return _run_glab("auth", "status", "--hostname", HOST).returncode == 0
    except FileNotFoundError:
        return False


_fixture_cache = {}


def _cache(name, fn):
    # A read-only evaluation must leave no artifacts, even in ignored paths.
    # Keep the normal persistent cache in the separate records checkout.
    if os.environ.get("EVAL_DDEV_DIR"):
        key = (ROOT, API, name)
        if key not in _fixture_cache:
            _fixture_cache[key] = fn()
        return _fixture_cache[key]
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    f = CACHE / name
    if f.exists():
        return json.loads(f.read_text())
    v = fn()
    f.write_text(json.dumps(v))
    return v

# --------------------------------------------------------------------------- config


def username():
    m = re.search(r"GitLab username \(git\.drupalcode\.org\): `([^`]+)`", EXPERTISE.read_text()) if EXPERTISE.exists() else None
    name = os.environ.get("CONTRIB_USER") or (m.group(1) if m else None)
    if name and not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
        sys.exit("invalid GitLab username")
    if not name:
        sys.exit("no username: set CONTRIB_USER or configure profile/expertise.md (see contributions/README.md)")
    return name


def user_id(name):
    return _cache("user-%s.json" % name, lambda: _get("users", {"username": name})[0]["id"])


def allowlist():
    m = re.search(r"ecosystem allowlist: (.+)$", README.read_text(), re.M)
    return (re.findall(r"`([^`]+)`", m.group(1)) if m else []) + own_projects()


def in_allowlist(project, allow):
    return any(fnmatch.fnmatchcase(project, pat) for pat in allow)


TRACKS = ("sprint", "initiative", "other")  # README "Tracks"; only `sprint` hours are reported to the initiative


def own_projects():
    """Projects we maintain outside the initiative: harvested like the allowlist, logged as track `other`."""
    path = ROOT / "profile/own-projects.txt"
    return [s.strip() for s in path.read_text().splitlines() if s.strip()] if path.exists() else []


def sprint_numbers(labels):
    return [int(m.group(1)) for m in (SPRINT_LABEL_RE.match(l.strip()) for l in labels) if m]


def is_sprint_label(label):
    return bool(SPRINT_LABEL_RE.match(label))


def suggest_track(proj, labels, nn, own=None):
    """`sprint` when labelled for sprint nn or an earlier one; `other` for our own projects; else `initiative`."""
    if any(n <= nn for n in sprint_numbers(labels)):
        return "sprint"
    if proj and in_allowlist(proj, own_projects() if own is None else own):
        return "other"
    return "initiative"


def track_of(it):
    """Effective track: an entry without a `track:` line predates the field and counts as `sprint`."""
    return it.get("track") if it.get("track") in TRACKS else "sprint"


def checkouts():
    """project -> local checkout branch, from the expertise.md table."""
    if not EXPERTISE.exists():
        return {}
    rows = re.findall(r"^\| ([\w-]+) \| ([^|]+?) \| [^|]+\|$", EXPERTISE.read_text(), re.M)
    return {p: b for p, b in rows if p not in ("Project", "---")}


def project_path(pid):
    return _cache("project-%s.json" % pid, lambda: _get("projects/%s" % pid)["path_with_namespace"])


def split_project(path):
    """'project/ai_context' -> ('ai_context', None); 'issue/ai_context-9100004' -> ('ai_context', 9100004)."""
    ns, name = path.split("/", 1)
    if ns == "issue":
        m = re.match(r"(.+)-(\d+)$", name)
        if m:
            return m.group(1), int(m.group(2))
    return name, None


def issue_from_mr(mr):
    """Issue iid an MR belongs to, by drupal.org conventions: fork branch prefix, then 'Issue #N' / '#N' in title or description."""
    for text in (mr.get("title") or "", mr.get("description") or ""):
        m = re.search(r"Issue #(\d+)\b", text)
        if m:
            return int(m.group(1))
    for text in (mr.get("source_branch") or "", mr.get("title") or "", mr.get("description") or ""):
        m = re.search(r"(?:^|#)(\d{6,8})\b", text)
        if m:
            return int(m.group(1))
    return None


def mr_issue(proj, mr_iid):
    return _cache("mr-%s-%s.json" % (proj, mr_iid),
                  lambda: issue_from_mr(_get("projects/project%%2F%s/merge_requests/%s" % (proj, mr_iid))))

# --------------------------------------------------------------------------- ledger parsing

ITEM_RE = re.compile(r"^### (?:\[(?P<proj>[\w-]+) #(?P<iid>\d+)\]\([^)]*\) — )?(?P<title>.+?)\s*$")
ACT_RE = re.compile(r"^- (?P<date>\d{4}-\d{2}-\d{2}) · (?P<est>~?)(?P<hours>\d+(?:\.\d+)?|\?)h · (?P<text>.*)$")
NOTES_RE = re.compile(r"\bNotes? (\d+(?:\s*(?:,|and)\s*\d+)*)")
PUSH_RE = re.compile(r"\bPush `([^`]+)`(?:\s*[×x](\d+))?")  # strict: prose like "push gates" must not count
OPEN_RE = re.compile(r"\bOpened ([#!]\d+)")
GEN_OPEN = "<!-- generated:"
GEN_CLOSE = "<!-- /generated -->"


def sprint_files():
    return sorted(CONTRIB.glob("[0-9]*-sprint-*.md"))


def sprint_window(path):
    """Header window; without one, count 14-day sprints from the newest earlier header (sprints are not all 14 days)."""
    m = HEADER_RE.search(path.read_text())
    if m:
        return int(m.group(2)), dt.date.fromisoformat(m.group(3)), dt.date.fromisoformat(m.group(4))
    year, nn = re.search(r"(\d{4})-sprint-(\d+)", path.name).groups()
    nn = int(nn)
    for f in sorted(path.parent.glob("[0-9]*-sprint-*.md"), reverse=True):
        h = HEADER_RE.search(f.read_text()) if f != path else None
        if h and int(h.group(2)) < nn:
            start = dt.date.fromisoformat(h.group(4)) + dt.timedelta(days=1 + 14 * (nn - int(h.group(2)) - 1))
            return nn, start, start + dt.timedelta(days=13)
    if int(year) != SPRINT1_START.year:
        sys.exit("%s: add the sprint window to the header (formula anchor is %s only)" % (path.name, SPRINT1_START.year))
    start = SPRINT1_START + dt.timedelta(days=14 * (nn - 1))
    return nn, start, start + dt.timedelta(days=13)


def sprint_label(nn):
    """`<year>Sprint<nn>`: the ledger header's label, else the year the sprint starts, counted from the header before it."""
    year = max(y for y, first in FIRST_SPRINT.items() if first <= max(nn, 1))
    for f in reversed(sprint_files()):
        h = HEADER_RE.search(f.read_text())
        if h and int(h.group(2)) == nn:
            return "%sSprint%d" % (h.group(1), nn)
        if h and int(h.group(2)) < nn:
            start = dt.date.fromisoformat(h.group(4)) + dt.timedelta(days=1 + 14 * (nn - int(h.group(2)) - 1))
            year = max(year, start.year)
            break
    return "%dSprint%d" % (year, nn)


def current_sprint(counts=None):
    """The sprint whose ledger dates cover today; past the last ledger, counted in 14-day steps from its end; with neither,
    the one with the most open issues in `counts`. `basis` says which; None when nothing decides."""
    today, last = dt.date.fromisoformat(TODAY), None
    for f in sprint_files():
        h = HEADER_RE.search(f.read_text())
        if not h:
            continue
        nn, start, end = int(h.group(2)), dt.date.fromisoformat(h.group(3)), dt.date.fromisoformat(h.group(4))
        if start <= today <= end:
            return {"sprint": nn, "label": sprint_label(nn), "start": start.isoformat(), "end": end.isoformat(), "basis": "ledger"}
        if end < today:
            last = (nn, end)
    if last:
        n = ((today - last[1]).days - 1) // 14
        start = last[1] + dt.timedelta(days=1 + 14 * n)
        nn = last[0] + n + 1
        return {"sprint": nn, "label": sprint_label(nn), "start": start.isoformat(), "end": (start + dt.timedelta(days=13)).isoformat(), "basis": "counted"}
    tagged = {n: c for n, c in (counts or {}).items() if isinstance(c, int) and c > 0}
    if not tagged:
        return None
    nn = max(tagged, key=lambda n: (tagged[n], -n))
    return {"sprint": nn, "label": sprint_label(nn), "start": None, "end": None, "basis": "labels"}


def parse_lines(lines):
    """Items: {proj, iid, title, line, role, domains, facts:(open_line, close_line) or None, activity:[...]}"""
    items, cur, in_act = [], None, False
    for i, line in enumerate(lines):
        m = ITEM_RE.match(line)
        if m:
            cur = {"proj": m.group("proj"), "iid": int(m.group("iid")) if m.group("iid") else None,
                   "title": m.group("title"), "line": i, "role": [], "domains": [], "track": None, "facts": None, "activity": []}
            items.append(cur)
            in_act = False
            continue
        if line.startswith("## ") and cur:
            cur = None
        if not cur:
            continue
        if line.startswith(GEN_OPEN + "facts"):
            cur["facts"] = [i, i if GEN_CLOSE in line else None]
        elif line.startswith(GEN_CLOSE) and cur["facts"] and cur["facts"][1] is None:
            cur["facts"][1] = i
        elif line.startswith("- role:"):
            cur["role"] = [r.strip() for r in line[7:].split(",") if r.strip()]
        elif line.startswith("- domains:"):
            cur["domains"] = re.findall(r"`([^`]+)`", line)
        elif line.startswith("- track:"):
            cur["track"] = line[8:].strip()
        elif line.startswith("#### Activity"):
            in_act = True
        elif in_act:
            a = ACT_RE.match(line)
            if a:
                text = a.group("text")
                notes = [int(n) for grp in NOTES_RE.findall(text) for n in re.split(r"\s*(?:,|and)\s*", grp)]
                pushes = sum(int(n or 1) for _, n in PUSH_RE.findall(text))
                opened = OPEN_RE.findall(text)
                hours = None if a.group("hours") == "?" else float(a.group("hours"))
                cur["activity"].append({"date": a.group("date"), "hours": hours, "est": bool(a.group("est")),
                                        "notes": notes, "pushes": pushes, "push_refs": [r for r, _ in PUSH_RE.findall(text)],
                                        "opened": opened, "line": i})
    for it in items:
        if it["facts"] and it["facts"][1] is None:
            print("  ! %s: facts block never closed; skipped" % it["title"], file=sys.stderr)
            it["facts"] = None
    return items


def parse_ledger(path):
    return parse_lines(path.read_text().split("\n"))


def ledger_index():
    """What the ledgers record: item-days, note ids, opened refs (proj, '#123'/'!45'), latest date, pushes (proj, ref, day)."""
    days, notes, opened, latest, pushes = set(), set(), set(), None, set()
    for f in sprint_files():
        for it in parse_ledger(f):
            for a in it["activity"]:
                if it["proj"]:
                    days.add((it["proj"], it["iid"], a["date"]))
                    notes.update(a["notes"])
                    opened.update((it["proj"], ref) for ref in a["opened"])
                    pushes.update((it["proj"], ref, a["date"]) for ref in a["push_refs"])
                latest = max(latest or a["date"], a["date"])
    return days, notes, opened, latest, pushes

# --------------------------------------------------------------------------- harvest


def classify(e, path):
    """Event -> (proj, iid, day, ev) with MR-scoped events resolved to their issue; None to ignore."""
    proj, fork_iid = split_project(path)
    day, kind = e["created_at"][:10], e["action_name"]
    ev = {"kind": kind, "at": e["created_at"], "id": e.get("target_id")}
    iid = None
    note = e.get("note")
    if note:
        ev.update(kind="comment", id=note["id"], on=note.get("noteable_type"))
        if note.get("noteable_type") == "MergeRequest":
            ev.update(kind="mr-comment", mr=note.get("noteable_iid"))
            iid = mr_issue(proj, note.get("noteable_iid"))
        else:
            iid = note.get("noteable_iid")
    elif kind.startswith("pushed"):
        pd = e.get("push_data") or {}
        ev.update(kind="push", ref=pd.get("ref"), commits=pd.get("commit_count"), title=pd.get("commit_title"))
        m = re.match(r"(\d{6,8})", pd.get("ref") or "")
        iid = fork_iid or (int(m.group(1)) if m else None)
    elif kind in ("opened", "closed", "accepted"):
        ev.update(target=e.get("target_type"), title=e.get("target_title"))
        if e.get("target_type") == "MergeRequest":
            ev["mr"] = e.get("target_iid")
            iid = mr_issue(proj, e.get("target_iid"))
        else:
            iid = e.get("target_iid")
    else:
        return None  # joined, deleted, ...
    return proj, iid, day, ev


def is_logged(proj, iid, day, ev, index, have_glab, user):
    days, notes, opened = index[:3]
    if ev["kind"] == "comment" and ev["id"] in notes:
        return True
    if ev.get("mr") and (proj, "!%s" % ev["mr"]) in opened and ev["kind"] != "mr-comment":
        return True
    if ev["kind"] == "opened" and (proj, "#%s" % iid) in opened:
        return True
    if (proj, iid, day) not in days:
        return False
    if ev["kind"] in ("comment", "mr-comment") and have_glab:
        # logged day, unreferenced note: drupalbot commands are never referenced; anything else is extra activity
        try:
            body = _get("projects/project%%2F%s/%s/%s/notes/%s" % (
                proj, "merge_requests" if ev["kind"] == "mr-comment" else "issues",
                ev["mr"] if ev["kind"] == "mr-comment" else iid, ev["id"]), auth=True).get("body", "")
            return body.lstrip().startswith("/do:")
        except Exception:
            return True
    return True


def harvest(since, allow, have_glab, user):
    uid = user_id(user)
    day_before = (dt.date.fromisoformat(since) - dt.timedelta(days=1)).isoformat()
    events = _paged("users/%s/events" % uid, {"after": day_before})  # `after` excludes that whole day
    index = ledger_index()
    groups, skipped = defaultdict(list), defaultdict(int)
    for e in events:
        if e["created_at"][:10] < since or not e.get("project_id"):
            continue
        c = classify(e, project_path(e["project_id"]))
        if not c:
            continue
        proj, iid, day, ev = c
        if not in_allowlist(proj, allow):
            labels = _cache("labels-%s-%s.json" % (proj, iid), lambda: _labels(proj, iid)) if iid else []
            if not any(is_sprint_label(l) or l.startswith("ai::") for l in labels):
                skipped["%s#%s" % (proj, iid or "?")] += 1
                continue
        if iid and is_logged(proj, iid, day, ev, index, have_glab, user):
            continue
        if not iid and ev.get("mr") and (proj, "!%s" % ev["mr"]) in index[2]:
            continue
        if not iid and ev["kind"] == "push" and (proj, ev.get("ref"), day) in index[4]:
            continue  # a push to a project branch or tag (no issue prefix) that the ledger cites with `Push \`ref\``
        key = iid or ("!%s" % ev["mr"] if ev.get("mr") else "?")
        groups[(proj, key, day)].append(ev)
    out = []
    for (proj, key, day), evs in sorted(groups.items(), key=lambda kv: (kv[0][2], kv[0][0], str(kv[0][1]))):
        iid = key if isinstance(key, int) else None
        url = ("https://%s/project/%s/-/issues/%s" % (HOST, proj, iid) if iid else
               "https://%s/project/%s/-/merge_requests/%s" % (HOST, proj, key[1:]) if key != "?" else
               "https://%s/project/%s" % (HOST, proj))
        out.append({"project": proj, "iid": iid, "ref": key if iid else "%s%s" % ("" if key == "?" else "", key),
                    "day": day, "events": sorted(evs, key=lambda x: x["at"]), "url": url, "unresolved": iid is None})
    return out, dict(skipped)


def _labels(proj, iid):
    try:
        return _get("projects/project%%2F%s/issues/%s" % (proj, iid)).get("labels", [])
    except Exception:
        return []


def enrich(groups):
    files = sprint_files()
    nn = sprint_window(files[-1])[0] if files else 0
    own = own_projects()
    for g in groups:
        if not g["iid"]:
            g.update(title=None, labels=[], state="MR could not be mapped to an issue")
        else:
            try:
                issue = _get("projects/project%%2F%s/issues/%s" % (g["project"], g["iid"]))
                g.update(title=issue["title"], labels=issue["labels"], state=issue["state"])
            except Exception as ex:
                g.update(title=None, labels=[], state="lookup failed: %s" % ex)
        g["track"] = suggest_track(g["project"], g["labels"], nn, own)
    return groups


def default_since():
    latest = ledger_index()[3]
    if latest:
        return latest
    files = sprint_files()
    return sprint_window(files[-1])[1].isoformat() if files else (dt.date.fromisoformat(TODAY) - dt.timedelta(days=14)).isoformat()


def cmd_harvest(args):
    global TIMEOUT
    stamp = CACHE / ("hook-last-run-codex" if os.getenv("CONTRIB_HOOK_CLIENT") == "codex" else "hook-last-run")
    if args.hook:
        TIMEOUT = 6
        if stamp.exists() and time.time() - stamp.stat().st_mtime < 1800:
            return
    try:
        allow = allowlist()
        since = args.since or default_since()
        have_glab = False if args.hook else glab_ok()
        groups, skipped = harvest(since, allow, have_glab, username())
    except (Exception, SystemExit) as ex:
        if args.hook:
            return
        sys.exit("harvest failed: %s" % ex)
    n = len(groups)
    if args.hook:
        CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp.touch()
        if n:
            print(json.dumps({"systemMessage": "%d unlogged contribution day(s) since %s — run /ai-contrib-log" % (n, since)}))
        return
    if args.count:
        print("%d unlogged contribution day(s) since %s" % (n, since))
        return
    groups = enrich(groups)
    if args.json:
        print(json.dumps({"since": since, "unlogged": groups, "skipped": skipped}, indent=1))
        return
    print("Unlogged activity since %s: %d item-day(s)" % (since, n))
    for g in groups:
        kinds = defaultdict(int)
        for e in g["events"]:
            kinds[e["kind"]] += 1
        ref = "%s#%s" % (g["project"], g["iid"]) if g["iid"] else "%s%s (issue unresolved)" % (g["project"], g["ref"] if g["ref"] != "?" else " push to project branch")
        print("- %s  %s  %s  [%s]  track: %s" % (g["day"], ref, g.get("title") or "", ", ".join("%s×%d" % kv for kv in kinds.items()), g.get("track", "?")))
        for e in g["events"]:
            if e["kind"] in ("comment", "mr-comment"):
                print("    %s %s %s%s" % (e["kind"], e["id"], e["at"][11:16], " on !%s" % e["mr"] if e.get("mr") else ""))
            elif e["kind"] == "push":
                print("    push %s (%s): %s" % (e["ref"], e["commits"], e["title"]))
            else:
                print("    %s %s %s" % (e["kind"], e.get("target"), e.get("title")))
    if skipped:
        print("Skipped (out of scope): " + ", ".join("%s (%d)" % kv for kv in skipped.items()))

# --------------------------------------------------------------------------- refresh


def outcome(issue_state, state_label, mr_state):
    if mr_state == "merged":
        return "merged"
    if state_label == "state::fixed":
        return "fixed"
    if state_label == "state::postponed":
        return "postponed"
    if issue_state == "closed":
        return "closed"
    for k in ("rtbc", "needsReview", "needsWork"):
        if state_label == "state::" + k:
            return k
    return "active"


def pick_related_mr(related, proj, iid):
    """The issue's own MR among related_merge_requests, or None.

    GitLab links any `!N` typed in the thread, so a note that means another
    project's !N also pulls the same-numbered MR of this project in, and a
    follow-up issue links its parent's MR. Drop MRs whose title names another
    issue, prefer MRs that name this one (title "Issue #<iid>" or source branch
    "<iid>-…"), then the old order: opened/merged first, lowest iid.
    """
    own = [r for r in related or [] if (r.get("references") or {}).get("full", "").startswith("project/%s!" % proj)]

    def names_issue(r):
        title = r.get("title") or ""
        branch = r.get("source_branch") or ""
        return re.search(r"#%d\b" % int(iid), title) is not None or branch.startswith("%d-" % int(iid))

    def names_other_issue(r):
        m = re.match(r"\s*(?:Draft:\s*)?(?:Resolve\s+)?\"?Issue #(\d+)", r.get("title") or "")
        return m is not None and int(m.group(1)) != int(iid)

    # A follow-up issue that links its parent's MR must not inherit it.
    own = [r for r in own if not names_other_issue(r)]
    own.sort(key=lambda r: (not names_issue(r), r.get("state") not in ("opened", "merged"), r["iid"]))
    return own[0]["iid"] if own else None


def facts_block(it, user, have_glab, old_lines):
    proj, iid = it["proj"], it["iid"]
    issue = _get("projects/project%%2F%s/issues/%s" % (proj, iid))
    labels = issue.get("labels", [])

    def pick(pre):
        return next((l for l in labels if l.startswith(pre)), None)

    state = issue["state"]
    parts = [state + (" " + issue["closed_at"][:10] if state == "closed" and issue.get("closed_at") else "")]
    parts.append(pick("state::") or "(no state label)")
    for pre in ("category::", "priority::"):
        if pick(pre):
            parts.append(pick(pre))
    if issue.get("milestone"):
        parts.append("milestone " + issue["milestone"]["title"])
    parts.append("author " + ((issue.get("author") or {}).get("username") or "?"))
    old = "\n".join(old_lines)
    m = re.search(r"- mr: !(\d+)", old)
    mr_iid = int(m.group(1)) if m else None
    if mr_iid is None:
        try:
            mr_iid = pick_related_mr(
                _get("projects/project%%2F%s/issues/%s/related_merge_requests" % (proj, iid)), proj, iid)
        except Exception:
            mr_iid = None
    mr_line, mr_state = "- mr: none", None
    if mr_iid:
        mr = _get("projects/project%%2F%s/merge_requests/%s" % (proj, mr_iid))
        mr_state = mr["state"]
        s = "- mr: !%s %s" % (mr_iid, mr_state)
        if mr_state == "merged":
            s += " %s by %s" % (mr["merged_at"][:10], (mr.get("merge_user") or {}).get("username", "?"))
        elif mr.get("draft"):
            s += " (draft)"
        mr_line = s + " → " + mr["target_branch"]
    lines = ["- outcome: " + outcome(state, pick("state::"), mr_state), "- issue: " + " · ".join(parts), mr_line]
    tags = [l for l in labels if is_sprint_label(l)] + [l for l in labels if l.startswith("ai::")]
    lines.append("- labels: " + (" · ".join(tags) if tags else "—"))
    if have_glab:
        notes, page = [], 1
        while page:
            chunk = _get("projects/project%%2F%s/issues/%s/notes?per_page=100&page=%d" % (proj, iid, page), auth=True)
            notes.extend(chunk)
            page = page + 1 if len(chunk) == 100 else 0
        ours = [n for n in notes if n["author"]["username"] == user and not n.get("system")]
        posts = [n for n in ours if not n["body"].lstrip().startswith("/do:")]
        lines.append("- our notes: %d%s" % (len(ours), " (%d posts, rest drupalbot commands)" % len(posts) if posts else ""))
    else:
        m = re.search(r"^- our notes: .*$", old, re.M)
        lines.append(m.group(0) if m else "- our notes: ?")
    return lines


def _hours(h, missing=0, blank_zero=False):
    if blank_zero and not h["hours"] and not missing:
        return "—"
    s = ("~" if h["est"] else "") + ("%g" % h["hours"])
    return s + (" (+%d unfilled)" % missing if missing else "")


def week_of(date_str):
    d = dt.date.fromisoformat(date_str)
    return (d - dt.timedelta(days=d.weekday())).isoformat()


def _track_bucket():
    return {t: {"hours": 0.0, "est": False, "missing": 0} for t in TRACKS}


def _add_hours(bucket, track, a):
    b = bucket[track]
    if a["hours"] is None:
        b["missing"] += 1
    else:
        b["hours"] += a["hours"]
        b["est"] |= a["est"]


def _track_cells(bucket):
    """Sprint h (reported), Off-sprint h, Other h."""
    return [_hours(bucket["sprint"], bucket["sprint"]["missing"])] + \
        [_hours(bucket[t], bucket[t]["missing"], blank_zero=True) for t in ("initiative", "other")]


WEEKLY_HEADER = ["| Week of | Items | Posts | Pushes | Sprint h | Off-sprint h | Other h |", "|---|---|---|---|---|---|---|"]


def weekly_block(items):
    def fresh():
        return {"items": set(), "posts": 0, "pushes": 0, "tracks": _track_bucket()}
    weeks, tot = defaultdict(fresh), fresh()
    for it in items:
        for a in it["activity"]:
            for wk in (weeks[week_of(a["date"])], tot):
                wk["items"].add(it["line"])
                wk["posts"] += len(a["notes"]) + len(a["opened"])
                wk["pushes"] += a["pushes"]
                _add_hours(wk["tracks"], track_of(it), a)
    rows = list(WEEKLY_HEADER)
    for w in sorted(weeks):
        wk = weeks[w]
        rows.append("| %s | %d | %d | %d | %s |" % (w, len(wk["items"]), wk["posts"], wk["pushes"], " | ".join(_track_cells(wk["tracks"]))))
    rows.append("| **Total** | **%d** | **%d** | **%d** | %s |" % (len(tot["items"]), tot["posts"], tot["pushes"],
                                                               " | ".join("**%s**" % c for c in _track_cells(tot["tracks"]))))
    return rows


def track_warnings(lines, items, nn, own=None):
    """Explicit `track:` lines that disagree with the item's current labels (refresh reports; never rewrites)."""
    out = []
    for it in items:
        if not it["proj"] or it["track"] is None:
            continue
        ref = "%s#%s" % (it["proj"], it["iid"])
        if it["track"] not in TRACKS:
            out.append("%s: unknown track `%s` (one of %s)" % (ref, it["track"], ", ".join(TRACKS)))
            continue
        if not it["facts"] or it["track"] == "other":
            continue
        labels = next((l[len("- labels: "):] for l in lines[it["facts"][0]:it["facts"][1] + 1] if l.startswith("- labels: ")), None)
        if labels is None:
            continue
        want = suggest_track(it["proj"], [x for x in labels.split(" · ") if x != "—"], nn, own)
        if want != it["track"]:
            out.append("%s: track %s, labels (%s) suggest %s" % (ref, it["track"], labels, want))
    return out


def replace_block(text, name, new_lines, refreshed=TODAY):
    pat = re.compile(r"<!-- generated:%s[^>]*-->\n?.*?<!-- /generated -->" % name, re.S)
    repl = "<!-- generated:%s refreshed=%s -->\n%s\n<!-- /generated -->" % (name, refreshed, "\n".join(new_lines))
    return pat.sub(lambda _: repl, text, count=1)


def rewrite_ledger(text, fetch):
    """Rewrite facts blocks (via fetch(item, old_lines) -> new_lines) and the weekly block. Pure; returns (text, changes)."""
    lines = text.split("\n")
    items = parse_lines(lines)
    edits, changes = [], []
    for it in items:
        if not it["proj"] or not it["facts"]:
            continue
        s, e = it["facts"]
        old = lines[s + 1:e]
        try:
            new = fetch(it, old)
        except Exception as ex:
            print("  ! %s#%s: %s" % (it["proj"], it["iid"], ex), file=sys.stderr)
            continue
        if new != old:
            edits.append((s, e, new))
            changes.append("%s#%s: %s" % (it["proj"], it["iid"], " | ".join(l for l in new if l not in old)))
    for s, e, new in sorted(edits, reverse=True):  # bottom-up so earlier offsets stay valid
        lines[s:e + 1] = ["<!-- generated:facts refreshed=%s -->" % TODAY] + new + [GEN_CLOSE]
    text = "\n".join(lines)
    items = parse_lines(text.split("\n"))
    return replace_block(text, "weekly", weekly_block(items)), changes, items


def refresh_ledger(path, user, have_glab):
    text, changes, items = rewrite_ledger(path.read_text(), lambda it, old: facts_block(it, user, have_glab, old))
    path.write_text(text)
    missing = ["%s %s" % (a["date"], it["title"][:50]) for it in items for a in it["activity"] if a["hours"] is None]
    return changes, missing, track_warnings(text.split("\n"), items, sprint_window(path)[0])


def parse_pre_initiative():
    p = CONTRIB / "pre-initiative.md"
    if not p.exists():
        return []
    secs, cur = [], None
    for line in p.read_text().split("\n"):
        m = re.match(r"^### ([\w-]+) — (\d+) MRs?[^,]*, (\d{4}-\d{2}-\d{2}) → (\d{4}-\d{2}-\d{2})", line)
        if m:
            cur = {"proj": m.group(1), "mrs": int(m.group(2)), "start": m.group(3), "end": m.group(4), "role": [], "domains": []}
            secs.append(cur)
        elif cur and line.startswith("- role:"):
            cur["role"] = [r.strip() for r in line[7:].split(",")]
        elif cur and line.startswith("- domains:"):
            cur["domains"] = re.findall(r"`([^`]+)`", line)
        elif line.startswith("## ") and cur:
            cur = None
    return secs


def weight(evidence):
    return 4 if evidence >= 5 else 3 if evidence >= 3 else 2 if evidence >= 2 else 1 if evidence else 0


def item_outcome(lines, it):
    if not it["facts"]:
        return None
    for l in lines[it["facts"][0]:it["facts"][1] + 1]:
        if l.startswith("- outcome: "):
            return l[11:].strip()
    return None


def history():
    files, pre, co = sprint_files(), parse_pre_initiative(), checkouts()
    dom = defaultdict(lambda: {"items": 0, "pre": 0, "sprints": set(), "last": ""})
    proj = defaultdict(lambda: {"items": 0, "roles": set(), "sprints": set(), "last": "", "pre_mrs": 0, "hours": 0.0, "est": False})
    roles, outcomes, hours, merged_by = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int)), [], defaultdict(lambda: {"items": 0, "projects": set()})
    for f in files:
        nn, start, end = sprint_window(f)
        lines = f.read_text().split("\n")
        items = parse_lines(lines)
        wk = defaultdict(lambda: {"items": set(), "tracks": _track_bucket()})
        for it in items:
            last = max((a["date"] for a in it["activity"]), default="")
            for d in it["domains"]:
                dom[d]["items"] += 1
                dom[d]["sprints"].add(nn)
                dom[d]["last"] = max(dom[d]["last"], last)
            for r in it["role"]:
                roles[nn][r] += 1
            if it["proj"]:
                p = proj[it["proj"]]
                p["items"] += 1
                p["roles"] |= set(it["role"])
                p["sprints"].add(nn)
                p["last"] = max(p["last"], last)
                oc = item_outcome(lines, it)
                if oc:
                    outcomes[nn][oc] += 1
                m = next((re.search(r"merged \d{4}-\d{2}-\d{2} by (\S+)", l) for l in lines[it["facts"][0]:it["facts"][1]] if "merged" in l), None) if it["facts"] else None
                if m:
                    merged_by[m.group(1)]["items"] += 1
                    merged_by[m.group(1)]["projects"].add(it["proj"])
            for a in it["activity"]:
                w = wk[week_of(a["date"])]
                w["items"].add(it["line"])
                _add_hours(w["tracks"], track_of(it), a)
                if a["hours"] is not None and it["proj"]:
                    proj[it["proj"]]["hours"] += a["hours"]
                    proj[it["proj"]]["est"] |= a["est"]
        for w in sorted(wk):
            hours.append((nn, w, len(wk[w]["items"])) + tuple(_track_cells(wk[w]["tracks"])))
    for s in pre:
        for d in s["domains"]:
            dom[d]["pre"] += 1
            dom[d]["last"] = max(dom[d]["last"], s["end"])
        p = proj[s["proj"]]
        p["pre_mrs"] += s["mrs"]
        p["roles"] |= set(s["role"])
        p["last"] = max(p["last"], s["end"])

    def sprints(v):
        return ", ".join(str(s) for s in sorted(v["sprints"])) or "—"

    out = ["# History (generated)", "",
           "Regenerated %s by `scripts/contrib/refresh.sh` from %d sprint ledger(s) and pre-initiative.md. Do not edit." % (TODAY, len(files)),
           "Derived weight: evidence = sprint items + 2 × pre-initiative project sections; ≥5 → 4, 3–4 → 3, 2 → 2, 1 → 1. "
           "`expertise.md` keeps the human-owned weights; compare at retro.", "",
           "## Domains", "", "| Domain | Sprint items | Pre-initiative | Sprints | Last touched | Derived weight |", "|---|---|---|---|---|---|"]
    for d in sorted(dom, key=lambda k: (-(dom[k]["items"] + 2 * dom[k]["pre"]), k)):
        v = dom[d]
        out.append("| `%s` | %d | %d | %s | %s | %d |" % (d, v["items"], v["pre"], sprints(v), v["last"] or "—", weight(v["items"] + 2 * v["pre"])))
    out += ["", "## Projects", "", "| Project | Sprint items | Hours | Pre-initiative MRs | Roles | Sprints | Last touched | Checkout |", "|---|---|---|---|---|---|---|---|"]
    for p in sorted(proj, key=lambda k: (-(proj[k]["items"] + proj[k]["pre_mrs"]), k)):
        v = proj[p]
        h = (("~" if v["est"] else "") + "%g" % v["hours"]) if v["hours"] else "—"
        out.append("| %s | %d | %s | %d | %s | %s | %s | %s |" % (p, v["items"], h, v["pre_mrs"], ", ".join(sorted(v["roles"])), sprints(v), v["last"] or "—", co.get(p, "—")))
    all_roles = sorted({r for nn in roles for r in roles[nn]})
    out += ["", "## Roles per sprint", "", "| Sprint | " + " | ".join(all_roles) + " |", "|---|" + "---|" * len(all_roles)]
    out += ["| %s | %s |" % (nn, " | ".join(str(roles[nn][r]) for r in all_roles)) for nn in sorted(roles)]
    all_oc = sorted({o for nn in outcomes for o in outcomes[nn]})
    out += ["", "## Outcomes per sprint (current state of items worked that sprint)", "", "| Sprint | " + " | ".join(all_oc) + " |", "|---|" + "---|" * len(all_oc)]
    out += ["| %s | %s |" % (nn, " | ".join(str(outcomes[nn][o]) for o in all_oc)) for nn in sorted(outcomes)]
    out += ["", "## Hours per week", "", "Sprint h is the reported number (items labelled for that sprint or an earlier one); Project hours above count every track.", "",
            "| Sprint | Week of | Items | Sprint h | Off-sprint h | Other h |", "|---|---|---|---|---|---|"]
    out += ["| %s | %s | %d | %s | %s | %s |" % row for row in hours]
    out += ["", "## Merged by", "", "| Maintainer | Items | Projects |", "|---|---|---|"]
    out += ["| %s | %d | %s |" % (u, v["items"], ", ".join(sorted(v["projects"]))) for u, v in sorted(merged_by.items(), key=lambda kv: -kv[1]["items"])]
    (CONTRIB / "history.md").write_text("\n".join(out) + "\n")


def refresh_pre_initiative(user):
    p = CONTRIB / "pre-initiative.md"
    projects = {s["proj"] for s in parse_pre_initiative()} if p.exists() else set()
    if not projects:
        return
    mrs = _paged("groups/project/merge_requests", {"author_username": user, "state": "all"})
    rows = ["| MR | Merged | Title |", "|---|---|---|"]
    for m in mrs:
        proj = m["references"]["full"].split("!")[0].split("/")[-1]
        if proj not in projects:
            continue
        merged = m["merged_at"][:10] if m.get("merged_at") else "(%s)" % m["state"]
        title = m["title"].replace("|", "\\|")
        rows.append("| %s!%s | %s | %s |" % (proj, m["iid"], merged, title))
    p.write_text(replace_block(p.read_text(), "mr-list", rows))


def notes_targets(argv):
    """`notes ai 9100003` (legacy positional) or `notes ai#9100003 ai_agents!71001 …` → [(project, kind, iid)]."""
    if len(argv) == 2 and argv[1].isdigit() and "#" not in argv[0] and "!" not in argv[0]:
        return [(argv[0], "issue", int(argv[1]))]
    return [parse_ref(a) for a in argv]


def cmd_notes(args):
    user = None if args.all else username()
    targets = notes_targets(args.refs)
    # Cache successful page sets only for this batch. Preserve output order and
    # repeated headings, never share mutable issue state across invocations.
    fetch = cache(_notes)
    for proj, kind, iid in targets:
        base = "projects/project%%2F%s/%ss/%d" % (proj, "issue" if kind == "issue" else "merge_request", iid)
        if len(targets) > 1:
            print("=== %s%s%d" % (proj, "#" if kind == "issue" else "!", iid))
        try:
            notes = fetch(base)
            if any(n.get("id") is None or not isinstance(n.get("created_at"), str)
                   or not isinstance(n.get("body"), str) or not isinstance(n.get("author"), dict)
                   or not isinstance(n["author"].get("username"), str) for n in notes):
                raise RuntimeError("invalid note response")
            if not args.all:
                notes = [n for n in notes if n["author"]["username"] == user]
        except (urllib.error.HTTPError, RuntimeError) as e:
            print("missing\t%s%s%d\t%s" % (proj, "#" if kind == "issue" else "!", iid,
                                            getattr(e, "code", "unavailable")))
            continue
        for n in notes:
            print("--- note %s · %s · %s\n%s\n" % (n["id"], n["created_at"][:16], n["author"]["username"], n["body"].rstrip()))


class BadRef(ValueError):
    """A malformed or wrong-kind reference on the command line: main() reports it and exits 2."""


def parse_ref(ref):
    """'ai#9100003' / 'project/ai#9100003' / 'ai!71006' → (project, kind, iid)."""
    m = re.match(r"^(?:project/)?([A-Za-z0-9_.-]+)([#!])(\d+)$", ref.strip())
    if not m:
        raise BadRef("bad ref %r (want project#iid or project!iid)" % ref)
    return m.group(1), ("issue" if m.group(2) == "#" else "mr"), int(m.group(3))


def lookup(refs, with_mrs=True, all_mrs=False):
    """One call for every candidate: issue state line + same-project MRs that reference the issue (the radar's issue→MR join)."""
    fetch = cache(_get)  # one snapshot per canonical endpoint in this batch
    rows = []
    for ref in refs:
        proj, kind, iid = parse_ref(ref)
        base = "projects/project%%2F%s/%ss/%d" % (proj, "issue" if kind == "issue" else "merge_request", iid)
        try:
            it = fetch(base)
        except urllib.error.HTTPError as e:
            rows.append(("missing", "%s%s%d" % (proj, "#" if kind == "issue" else "!", iid), str(e.code)))
            continue
        labels = [l for l in it.get("labels", []) if is_sprint_label(l) or l.startswith(("state::", "ai::"))]
        who = ";".join(a["username"] for a in it.get("assignees", [])) if kind == "issue" else (it.get("author") or {}).get("username", "")
        rows.append((kind, ref, it.get("state", ""), ",".join(labels), who, (it.get("updated_at") or "")[:10], it.get("title", "")))
        if kind == "issue" and with_mrs:
            try:
                related = fetch(base + "/related_merge_requests") or []
            except urllib.error.HTTPError as e:  # a missing join is a line, never a traceback (the caller must not re-probe)
                rows.append(("missing", "%s related_merge_requests" % ref, str(e.code)))
                related = []
            for mr in related:
                same = mr.get("project_id") == it.get("project_id") and issue_from_mr(mr) == iid
                if not (same or all_mrs):
                    continue
                rows.append(("mr" if same else "xref", ref, (mr.get("references") or {}).get("full", "!%s" % mr.get("iid")), mr.get("state", ""),
                             "DRAFT" if mr.get("draft") else "ready", mr.get("target_branch", ""), (mr.get("author") or {}).get("username", ""),
                             (mr.get("updated_at") or "")[:10], mr.get("title", "")))
    return rows


def _context_list(path, auth=False):
    rows = _get(path, auth=auth)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise RuntimeError("invalid list response")
    return rows


def _notes(base, auth=True):
    """Non-system notes oldest first; page-size pagination (the glab branch of _get exposes no headers)."""
    out, page = [], 1
    while page:
        chunk = _context_list("%s/notes?per_page=100&sort=asc&page=%d" % (base, page), auth=auth)
        out.extend(n for n in chunk if not n.get("system"))
        page = page + 1 if len(chunk) == 100 else 0
    return out


def context(ref, mr_iid=None, with_notes=True, *, coverage=None):
    """Everything a review/build needs before Phase 0, in one call: issue, its MRs (or --mr), latest returned head pipeline, notes."""
    # Text-only receipt. Include counts and local labels, never remote free text.
    def fetched(source, status):
        if coverage is not None:
            coverage.append((source, status))

    failures = (urllib.error.HTTPError, RuntimeError)
    proj, kind, iid = parse_ref(ref)
    if kind != "issue":
        raise BadRef("context wants an issue ref (project#iid); pass the MR with --mr")
    pbase = "projects/project%%2F%s" % proj
    rows = []
    try:
        it = _get("%s/issues/%d" % (pbase, iid))
    except failures as e:
        fetched("issue", "unavailable")
        fetched("mrs", "not_attempted")
        fetched("notes", "not_attempted")
        return [("missing", "issue %s" % ref, str(getattr(e, "code", "unavailable")))]
    if not isinstance(it, dict) or it.get("iid") != iid:
        fetched("issue", "unavailable")
        fetched("mrs", "not_attempted")
        fetched("notes", "not_attempted")
        return [("missing", "issue %s" % ref, "invalid issue response")]
    fetched("issue", "ok")
    labels = [l for l in it.get("labels", []) if is_sprint_label(l) or l.startswith(("state::", "ai::", "category::", "priority::"))]
    rows.append(("issue", ref, it.get("state", ""), ",".join(labels), ";".join(a["username"] for a in it.get("assignees", [])),
                 (it.get("updated_at") or "")[:10], it.get("title", ""), it.get("web_url", "")))
    rows.append(("description", ref, it.get("description") or ""))
    mrs = []
    try:
        if mr_iid:
            mr = _get("%s/merge_requests/%d" % (pbase, mr_iid))
            if not isinstance(mr, dict) or mr.get("iid") != mr_iid:
                raise RuntimeError("invalid MR response")
            mrs = [mr]
            fetched("mrs", "ok selected=1 explicit")
        else:
            related = _context_list("%s/issues/%d/related_merge_requests" % (pbase, iid))
            mrs = [mr for mr in related if mr.get("project_id") == it.get("project_id") and issue_from_mr(mr) == iid]
            fetched("mrs", "ok matched=%d returned=%d first_page" % (len(mrs), len(related)))
    except failures as e:
        source = "mr %s!%d" % (proj, mr_iid) if mr_iid else "related_merge_requests %s" % ref
        rows.append(("missing", source, str(getattr(e, "code", "unavailable"))))
        fetched("mrs", "unavailable")
        fetched("mr_notes", "not_attempted")
    for index, mr in enumerate(mrs, 1):
        rows.append(("mr", ref, (mr.get("references") or {}).get("full") or "%s!%s" % (proj, mr.get("iid")), mr.get("state", ""),
                     "DRAFT" if mr.get("draft") else "ready", mr.get("source_branch", ""), mr.get("target_branch", ""), mr.get("sha", ""),
                     (mr.get("author") or {}).get("username", ""), (mr.get("updated_at") or "")[:10], str(mr.get("changes_count", "")), mr.get("title", ""), mr.get("web_url", "")))
        if mr.get("description"):
            rows.append(("description", rows[-1][2], mr["description"]))
        try:
            pipes = _context_list("%s/merge_requests/%d/pipelines" % (pbase, mr["iid"]))
            fetched("mr%d_pipelines" % index, "ok returned=%d" % len(pipes))
        except failures as e:
            rows.append(("missing", "pipelines %s!%s" % (proj, mr.get("iid")), str(getattr(e, "code", "unavailable"))))
            fetched("mr%d_pipelines" % index, "unavailable")
            if coverage is not None:
                continue
            pipes = []  # Preserve the existing pipeline placeholder in machine-readable output.
        if pipes:
            # An older revision can finish after a push. Keep the most recent
            # link for investigation if no returned pipeline verifies this head.
            head = mr.get("sha")
            match = next((p for p in pipes if head and p.get("sha") == head), None)
            pl = match or pipes[0]
            status = pl.get("status", "") if match else "unverified"
            rows.append(("pipeline", "%s!%s" % (proj, mr.get("iid")), str(pl.get("id", "")), status, pl.get("sha", ""), pl.get("web_url", "")))
        else:
            rows.append(("pipeline", "%s!%s" % (proj, mr.get("iid")), "", "none", "", ""))
    if with_notes:
        sources = [("issue", "%s/issues/%d" % (pbase, iid))]
        sources.extend(("mr", "%s/merge_requests/%d" % (pbase, mr["iid"])) for mr in mrs)
        for index, (where, base) in enumerate(sources):
            label = "mr%d_notes" % index if index else "issue_notes"
            try:
                notes = _notes(base)
                fetched(label, "ok non_system=%d" % len(notes))
                for n in notes:
                    rows.append(("note", where, str(n.get("id", "")), (n.get("author") or {}).get("username", ""), (n.get("created_at") or "")[:16], n.get("body") or ""))
            except failures as e:
                fetched(label, "unavailable")
                rows.append(("missing", "notes %s" % where, str(getattr(e, "code", e))[:80]))
    else:
        fetched("notes", "skipped")
    return rows


def print_rows(rows):
    """TSV; multi-line fields (description, note bodies) become delimited blocks."""
    for r in rows:
        if r[0] in ("description", "note"):
            head, body = r[:-1], r[-1]
            print("\t".join(str(x) for x in head) + "\t<<<")
            # A literal closing delimiter in user content cannot end the body.
            # The JSON form remains lossless for machine consumers.
            print("\n".join(" >>>" if line == ">>>" else line
                            for line in body.rstrip().splitlines()))
            print(">>>")
        else:
            print("\t".join(str(x) for x in r))


def cmd_context(args):
    coverage = None if args.json else []
    rows = context(args.ref, mr_iid=args.mr, with_notes=not args.no_notes, coverage=coverage)
    if args.json:
        print(json.dumps(rows))
    else:
        if rows and rows[0][0] == "issue":
            print("# Fetch coverage", *(name + "=" + state for name, state in coverage), sep=" | ")
        print_rows(rows)


def sprint_totals(baseline, span=3):
    """Open-issue totals for sprints NN..NN+span-1 at group scope, from x-total (one call each)."""
    out = []
    for n in range(baseline, baseline + span):
        row, hdr = {"sprint": n, "label": sprint_label(n)}, {}
        try:
            _get("groups/project/issues", {"state": "opened", "labels": row["label"], "per_page": 1}, hdr)
            row["group"] = int(hdr.get("x-total") or 0)
        except urllib.error.HTTPError as e:
            row["group"] = "missing:%s" % e.code
        out.append(row)
    return out


def sprint_labels(nn):
    """Histogram of open issues of sprint NN at group scope (every page): lane/state labels and per-project counts."""
    label, labels, projects, cap = sprint_label(nn), {}, {}, 50  # 5,000 issues; a sprint never had more than ~130
    try:
        items = _paged("groups/project/issues", {"state": "opened", "labels": label}, max_pages=cap)
    except urllib.error.HTTPError as e:
        return [("missing", "groups/project/issues " + label, str(e.code))]
    for it in items:
        for l in it.get("labels", []):
            if l.startswith(("ai::", "state::")):
                labels[l] = labels.get(l, 0) + 1
        ref = (it.get("references") or {}).get("full") or ""
        proj = ref.split("#")[0].split("/")[-1] if ref else (it.get("web_url") or "").split("/project/")[-1].split("/")[0]
        if proj:
            projects[proj] = projects.get(proj, 0) + 1
    rows = [("issues", label, len(items))]
    if len(items) >= cap * 100:
        rows.append(("incomplete", label, "pagination cap of %d pages hit; counts are partial" % cap))
    rows += [("label", k, v) for k, v in sorted(labels.items(), key=lambda kv: (-kv[1], kv[0]))]
    rows += [("project", k, v) for k, v in sorted(projects.items(), key=lambda kv: (-kv[1], kv[0]))]
    return rows


def cmd_sprint(args):
    if args.labels:
        for r in sprint_labels(args.labels):
            print("\t".join(str(x) for x in r))
        return
    current = current_sprint()
    if args.baseline is None and not current:
        sys.exit("sprint: no ledger dates to go by; pass --baseline <NN>")
    rows = sprint_totals(current["sprint"] if args.baseline is None else args.baseline, args.span)
    current = current or current_sprint({r["sprint"]: r["group"] for r in rows})
    if args.json:
        print(json.dumps({"current": current, "sprints": rows})); return
    if current:
        print("current\t%d\tlabel=%s\tstart=%s\tend=%s\tbasis=%s" % (current["sprint"], current["label"], current["start"] or "?", current["end"] or "?", current["basis"]))
    else:
        print("current\t?\tbasis=none")
    for r in rows:
        print("sprint\t%d\tgroup=%s\tlabel=%s" % (r["sprint"], r["group"], r["label"]))


def cmd_lookup(args):
    rows = lookup(args.refs, with_mrs=not args.no_mrs, all_mrs=args.all_mrs)
    if args.json:
        print(json.dumps(rows))
        return
    for r in rows:
        print("\t".join(str(x) for x in r))

# --------------------------------------------------------------------------- hours by local day

TRACK_COL = {"sprint": "Sprint h", "initiative": "Off-sprint h", "other": "Other h"}


def hours_rows(entries, tzname="America/New_York"):
    """Markdown lines: sprint hours per local day. entries: {proj, iid, track, hours, est, date (UTC day), ts (ISO UTC or None)}.

    An entry lands on the local day of `ts` (the post time); without one it stays on its ledger UTC day and is listed below the table."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(tzname)
    days, abbrs, shifted, undated, unfilled = defaultdict(list), set(), [], [], 0
    for e in entries:
        ref = "%s #%s" % (e["proj"], e["iid"]) if e["proj"] else e["title"]
        if e["hours"] is None:
            unfilled += 1
        local = None
        if e.get("ts"):
            local = dt.datetime.fromisoformat(e["ts"].replace("Z", "+00:00")).astimezone(tz)
            abbrs.add(local.strftime("%Z"))
            day = local.date().isoformat()
            if day != e["date"]:
                shifted.append("%s (%s) was posted at %s on %s; the ledger records it on %s UTC."
                               % (ref, _hours({"hours": e["hours"] or 0, "est": e["est"]}) + "h", local.strftime("%H:%M %Z"), day[5:], e["date"][5:]))
        else:
            day = e["date"]
            undated.append("%s on %s" % (ref, day[5:]))
        days[day].append((local.strftime("%H:%M") if local else "99:99", ref, e))
    cols = [t for t in TRACKS if t != "other" or any(track_of(e) == "other" for e in entries)]
    label = "/".join(sorted(abbrs)) or tzname
    out = ["| Day (%s) | %s | Items |" % (label, " | ".join(TRACK_COL[t] for t in cols)), "|---|" + "---|" * (len(cols) + 1)]
    total = _track_bucket()
    for day in sorted(days):
        bucket, parts, prev = _track_bucket(), [], None
        for _, ref, e in sorted(days[day], key=lambda r: r[0]):
            track = track_of(e)
            _add_hours(bucket, track, e)
            _add_hours(total, track, e)
            proj, _, num = ref.partition(" #")
            h = "?" if e["hours"] is None else _hours({"hours": e["hours"], "est": e["est"]})
            tag = "" if track == "sprint" else (", off-sprint" if track == "initiative" else ", other")
            parts.append("%s (%s%s)" % ("#" + num if num and proj == prev else ref, h, tag))
            prev = proj if num else None
        d = dt.date.fromisoformat(day)
        out.append("| %s %s | %s | %s |" % (d.strftime("%a"), day[5:], " | ".join(_hours(bucket[t], blank_zero=True) for t in cols), ", ".join(parts)))
    out.append("| **Total** | %s | |" % " | ".join("**%s**" % _hours(total[t], blank_zero=True) for t in cols))
    out.append("")
    out.extend("- Day shift: " + s for s in shifted)
    if not shifted:
        out.append("- Day shift: none; every entry falls on the same %s day as its UTC ledger day." % label)
    if undated:
        out.append("- No post timestamp, kept on the ledger's UTC day: %s." % "; ".join(undated))
    if unfilled:
        out.append("- %d activity line(s) still `?h`." % unfilled)
    out.append("- Hours land on the day the entry was posted, not necessarily the day the work was done. Only Sprint h is reported.")
    return out


def hours_entries(path, have_glab, offline=False):
    """Ledger activity lines with the UTC post time of each: its last note, else the issue/MR it opened, else None."""
    entries = []
    for it in parse_ledger(path):
        acts = it["activity"]
        if not acts:
            continue
        times, base = {}, None
        if not offline and it["proj"]:
            base = "projects/project%%2F%s" % it["proj"]
            if have_glab and any(a["notes"] for a in acts):
                try:
                    times = {n["id"]: n["created_at"] for n in _notes("%s/issues/%d" % (base, it["iid"]))}
                except (RuntimeError, urllib.error.HTTPError, ValueError):
                    times = {}
        for a in acts:
            ts = next((times[n] for n in reversed(a["notes"]) if n in times), None)
            if not ts and base and a["opened"]:
                kind, num = ("issues" if a["opened"][-1][0] == "#" else "merge_requests"), a["opened"][-1][1:]
                try:
                    ts = (_get("%s/%s/%s" % (base, kind, num)) or {}).get("created_at")
                except urllib.error.HTTPError:
                    ts = None
            entries.append({"proj": it["proj"], "iid": it["iid"], "title": it["title"], "track": it["track"],
                            "hours": a["hours"], "est": a["est"], "date": a["date"], "ts": ts})
    return entries


def cmd_hours(args):
    files = sprint_files()
    if args.sprint:
        files = [f for f in files if sprint_window(f)[0] == args.sprint]
    if not files:
        sys.exit("no ledger for sprint %s" % (args.sprint or "(any)"))
    path = files[-1]
    nn, start, end = sprint_window(path)
    have_glab = not args.offline and glab_ok()
    zone = "UTC" if args.offline else args.tz
    note = " — offline, ledger dates only" if args.offline else (
        "" if have_glab else " — glab not authenticated: note times unavailable")
    print("Sprint %d (%s → %s), hours by %s day%s\n" % (nn, start, end, zone, note))
    print("\n".join(hours_rows(hours_entries(path, have_glab, args.offline), zone)))


def cmd_refresh(args):
    user = username()
    have_glab = glab_ok()
    if not have_glab:
        print("glab not authenticated: keeping existing 'our notes' lines", file=sys.stderr)
    files = [(ROOT / f).resolve() for f in args.ledgers] if args.ledgers else sprint_files()
    if any(f.is_symlink() or f.resolve().parent != CONTRIB or not f.match("[0-9]*-sprint-*.md") for f in files):
        sys.exit("refresh requires sprint ledgers under the configured contributions/ directory")
    if not files:
        sys.exit("no sprint ledgers yet; create one with ai-contrib-log")
    for f in files:
        changes, missing, tracks = refresh_ledger(f, user, have_glab)
        print("%s: %d facts block(s) changed" % (f.relative_to(ROOT), len(changes)))
        for c in changes:
            print("  " + c)
        if missing:
            print("  hours missing (?h): " + "; ".join(missing))
        for w in tracks:
            print("  track check: " + w)
    refresh_pre_initiative(user)
    history()
    print("contributions/history.md regenerated")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.required = True
    h = sub.add_parser("harvest", help="list activity not yet in a ledger")
    h.add_argument("--since", help="ISO date, inclusive (default: latest activity line in any ledger)")
    h.add_argument("--count", action="store_true", help="print only the count")
    h.add_argument("--hook", action="store_true", help="Stop-hook mode: JSON systemMessage when unlogged > 0, 30-min cache, silent on error")
    h.add_argument("--json", action="store_true")
    h.set_defaults(fn=cmd_harvest)
    n = sub.add_parser("notes", help="print our notes on issues/MRs (id, time, body) — many refs in one call; honors DRUPALCODE_API / CONTRIB_GLAB")
    n.add_argument("refs", nargs="+", help="project#iid / project!iid (many at once), or the legacy `<project> <iid>` pair")
    n.add_argument("--all", action="store_true", help="every non-system note, not only ours")
    n.set_defaults(fn=cmd_notes)
    l = sub.add_parser("lookup", help="batched issue/MR lookup for triage: state, labels, assignee, and same-project MRs per ref — one call for many refs")
    l.add_argument("refs", nargs="+", help="project#iid or project!iid (e.g. ai#9100003 ai_agents!71001)")
    l.add_argument("--no-mrs", action="store_true", help="skip the related_merge_requests join")
    l.add_argument("--all-mrs", action="store_true", help="also print cross-referenced MRs from other issues/projects (as 'xref')")
    l.add_argument("--json", action="store_true")
    l.set_defaults(fn=cmd_lookup)
    c = sub.add_parser("context", help="one-call review/build context: issue + description, its MRs (or --mr), latest returned head pipeline, notes")
    c.add_argument("ref", help="project#iid")
    c.add_argument("--mr", type=int, help="MR iid to use instead of the related-MR join")
    c.add_argument("--no-notes", action="store_true")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_context)
    sp = sub.add_parser("sprint", help="current sprint from the ledger dates, and open-issue totals for it and the next two (x-total)")
    sp.add_argument("--labels", type=int, metavar="NN", help="instead: label and per-project histogram of the sprint's open issues (every page)")
    sp.add_argument("--baseline", type=int, help="first sprint to count (default: the current one; required without a ledger)")
    sp.add_argument("--span", type=int, default=3)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(fn=cmd_sprint)
    r = sub.add_parser("refresh", help="rewrite generated blocks, pre-initiative MR list, and history.md")
    r.add_argument("ledgers", nargs="*", help="ledger files (default: all sprint ledgers)")
    r.set_defaults(fn=cmd_refresh)
    hr = sub.add_parser("hours", help="sprint hours per local day (markdown table); an entry lands on the day its note was posted")
    hr.add_argument("--sprint", type=int, metavar="NN", help="sprint number (default: newest ledger)")
    hr.add_argument("--offline", action="store_true", help="use only UTC ledger dates, without GitLab or glab")
    hr.add_argument("--tz", default="America/New_York", help="IANA timezone (default America/New_York: EST/EDT)")
    hr.set_defaults(fn=cmd_hours)
    args = ap.parse_args()
    if getattr(args, "hook", False) and not CONTRIB.is_dir():
        return
    try:
        args.fn(args)
    except BadRef as ex:
        print("contrib.py: %s" % ex, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
