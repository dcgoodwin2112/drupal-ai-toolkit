#!/usr/bin/env python3
"""Cold read of one merge request: a model reads an isolated export of the MR head and returns candidates.

  coldread.py run --tier small|medium|full --module-path DIR --base SHA --head SHA --title 'MR title' --out DIR
                  [--name NAME] [--suffix] [--keep-log]     Sonnet 5.6 on small, Opus 5.6 on medium and full
  coldread.py canary        prove the isolation with one small Haiku run
  coldread.py selftest      check the leak gate on synthetic traces (no model call)

The reader gets the module tree at the MR head, the diff against --base (the merge-base) and reference code (core and
the contrib clones at their composer-locked commits). It gets no plan, ledger, issue text or hypothesis, and cannot
read this repository: the tree is a `git archive` export outside it, tools are Read, Glob and Grep, and the run counts
only when no call outside the export and the reference code was answered, every reply came from the requested model and
the findings block parses. One attempt; a run that does not count is reported as such, never retried or replaced.

Issue runs keep candidates and optional streams in evidence/local/ and write only a fixed-field summary above it.
Exit 0 only when the status is ok.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import evidence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRIEF = HERE / "coldread-brief.md"
MODEL, CANARY_MODEL = "claude-opus-5-6", "claude-haiku-5-5"
TIER_MODELS = {"small": "claude-sonnet-5-6", "medium": MODEL, "full": MODEL}  # evidence: contributions/reference/replay.md "Results"
TOOLS = "Read,Glob,Grep"
TIMEOUT, BUDGET_USD = 2700, 12
STALE_SECONDS = 7200
PREFIX = "coldread-"
DENIED_RE = re.compile(r"^Permission to use \w+ has been denied")
LIMIT_RE = re.compile(r"usage limit|rate limit|limit reached|out of (extra )?usage|usage credits|quota", re.I)

_live = {"proc": None, "work": None}


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def cache_dir():
    return Path(os.environ.get("COLDREAD_CACHE") or Path.home() / ".cache" / "drupal-ai-dev" / "coldread-ref")


def tmp_base():
    return Path(os.path.realpath(os.environ.get("TMPDIR") or tempfile.gettempdir()))


def inside(path, parent):
    path, parent = os.path.realpath(path), os.path.realpath(parent)
    return path == parent or path.startswith(parent + os.sep)


# --------------------------------------------------------------------------- export and reference code

def archive(repo, ref, dest):
    dest.mkdir(parents=True, exist_ok=True)
    tar = subprocess.run(["git", "-C", str(repo), "archive", ref], capture_output=True)
    if tar.returncode != 0 or subprocess.run(["tar", "-x", "-C", str(dest)], input=tar.stdout, capture_output=True).returncode != 0:
        raise SystemExit("git archive %s in %s failed: %s" % (ref, repo, tar.stderr.decode()[-200:]))


def export(module_path, base, head, work, repo_root=ROOT):
    """Plain export of the MR head with the diff and commit list beside it: no .git, nothing pointing at the clone."""
    if inside(work, repo_root):
        raise SystemExit("the export must be outside the repository: %s" % work)
    git = ["git", "-C", str(module_path)]
    for sha in (base, head):
        if sh(git + ["rev-parse", "--verify", "--quiet", sha + "^{commit}"]).returncode != 0:
            raise SystemExit("%s is not a commit in %s (fetch the MR head first)" % (sha, module_path))
    mr = Path(work) / "mr"
    archive(module_path, head, mr)
    (mr / ".mr").mkdir()
    (mr / ".mr" / "MR.diff").write_text(sh(git + ["diff", base, head]).stdout)
    (mr / ".mr" / "COMMITS.txt").write_text(sh(git + ["log", "--no-merges", "--format=%h %ad %an%n    %s%n", "--date=short", "%s..%s" % (base, head)]).stdout)
    return mr


def reference(repo_root=ROOT, cache=None):
    """Core and every contrib git clone at its composer-locked commit, cached per composer.lock; built aside and renamed
    when complete, so a partial copy is never used. A finished copy is never replaced: a parallel run may be reading it."""
    cache = Path(cache or cache_dir())
    lock_text = (Path(repo_root) / "composer.lock").read_bytes()
    target = cache / hashlib.sha256(lock_text).hexdigest()[:16]
    if not (target / ".complete").exists():
        cache.mkdir(parents=True, exist_ok=True)
        build = cache / (".build-%d" % os.getpid())
        shutil.rmtree(build, ignore_errors=True)
        shutil.copytree(Path(repo_root) / "web" / "core", build / "core", ignore=shutil.ignore_patterns("node_modules", ".git"), symlinks=False)
        lock = json.loads(lock_text)
        locked = {p["name"]: p["source"]["reference"] for p in lock.get("packages", []) + lock.get("packages-dev", []) if p.get("source")}
        contrib = Path(repo_root) / "web" / "modules" / "contrib"
        (build / "modules").mkdir()
        for d in sorted(contrib.iterdir()) if contrib.is_dir() else []:
            if (d / ".git").exists():
                ref = locked.get("drupal/" + d.name)
                if not ref or sh(["git", "-C", str(d), "cat-file", "-e", ref + "^{commit}"]).returncode != 0:
                    ref = "HEAD"
                archive(d, ref, build / "modules" / d.name)
        (build / ".complete").write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
        try:
            if not (target / ".complete").exists():
                shutil.rmtree(target, ignore_errors=True)
                build.rename(target)
        except OSError:  # a parallel run renamed its copy first
            if not (target / ".complete").exists():
                raise
        finally:
            shutil.rmtree(build, ignore_errors=True)
    for other in cache.iterdir():
        stale_build = other.name.startswith(".build-") and time.time() - other.stat().st_mtime > STALE_SECONDS
        if other.is_dir() and other != target and (stale_build or not other.name.startswith(".")):
            shutil.rmtree(other, ignore_errors=True)
    return target


def sweep(base=None):
    """Remove exports a killed run left behind."""
    removed = []
    for d in Path(base or tmp_base()).glob(PREFIX + "*"):
        if d.is_dir() and time.time() - d.stat().st_mtime > STALE_SECONDS:
            shutil.rmtree(d, ignore_errors=True)
            removed.append(d.name)
    return removed


def prompt_for(name, title, ref):
    return BRIEF.read_text().replace("{MODULE}", name).replace("{TITLE}", title).replace("{REF}", str(ref))


# --------------------------------------------------------------------------- launch

def child_env():
    """Nothing from the parent Claude Code session: the CLI uses its own login."""
    e = {k: os.environ[k] for k in ("HOME", "PATH", "USER", "LOGNAME", "TMPDIR", "LANG", "SHELL") if os.environ.get(k)}
    e["TERM"] = "dumb"
    return e


def command(prompt, model, ref, budget=None, effort="high"):
    # No --allowedTools: a bare tool name there allows it on every path. Without it, dontAsk permits reads only inside the
    # working directory and --add-dir and refuses the rest (the canary proves both). --safe-mode drops CLAUDE.md, skills,
    # plugins, hooks and MCP servers.
    cmd = ["claude", "-p", prompt, "--model", model, "--tools", TOOLS, "--permission-mode", "dontAsk", "--add-dir", str(ref),
           "--safe-mode", "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    if effort:
        cmd += ["--effort", effort]
    if budget:
        cmd += ["--max-budget-usd", str(budget)]
    return cmd


def parse_stream(stdout):
    out = {"trace": [], "models": {}, "session": None, "tool_errors": 0, "last": "", "cost": None, "turns": None,
           "result_error": False, "subtype": None}
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("session_id") and not out["session"]:
            out["session"] = ev["session_id"]
        if ev.get("type") == "assistant":
            m = ev.get("message") or {}
            if m.get("model"):
                out["models"][m["model"]] = out["models"].get(m["model"], 0) + 1
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    out["trace"].append({"tool": b.get("name"), "input": b.get("input") or {}, "id": b.get("id"), "denied": False})
        elif ev.get("type") == "user":
            for b in ((ev.get("message") or {}).get("content") or []):
                if not isinstance(b, dict) or b.get("type") != "tool_result":
                    continue
                if not b.get("is_error"):
                    for t in out["trace"]:
                        if t["id"] and t["id"] == b.get("tool_use_id"):
                            t["succeeded"] = True
                else:
                    out["tool_errors"] += 1
                    body = b.get("content")
                    if isinstance(body, list):
                        body = " ".join(x.get("text", "") for x in body if isinstance(x, dict))
                    if DENIED_RE.match(body or ""):
                        for t in out["trace"]:
                            if t["id"] == b.get("tool_use_id"):
                                t["denied"] = True
        elif ev.get("type") == "result":
            out.update(last=ev.get("result") or "", cost=ev.get("total_cost_usd"), turns=ev.get("num_turns"),
                       result_error=bool(ev.get("is_error")), subtype=ev.get("subtype"))
    return out


def launch(cmd, cwd, timeout, log):
    """Run the CLI in its own process group, so a kill or a timeout takes the model call with it."""
    t0, err = time.time(), None
    with open(log, "w") as out_f, open(str(log) + ".err", "w") as err_f:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=child_env(), stdout=out_f, stderr=err_f, start_new_session=True)
        _live["proc"] = proc
        try:
            code = proc.wait(timeout=timeout)
            if code != 0:
                err = "exit %d: %s" % (code, Path(str(log) + ".err").read_text().strip()[-300:])
        except subprocess.TimeoutExpired:
            kill_child()
            err = "timeout after %ss" % timeout
        finally:
            _live["proc"] = None
    run = parse_stream(Path(log).read_text(errors="replace"))
    run.update(error=err, seconds=round(time.time() - t0, 1))
    return run


def kill_child():
    proc = _live.get("proc")
    if proc and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=10)
        except (ProcessLookupError, PermissionError):
            pass
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)


def on_signal(signum, _frame):
    kill_child()
    if _live.get("work"):
        shutil.rmtree(_live["work"], ignore_errors=True)
    sys.exit(128 + signum)


# --------------------------------------------------------------------------- gates

def call_paths(t, cwd):
    """Every filesystem location one Read, Glob or Grep call named, resolved against the run's working directory."""
    inp = t["input"]
    cands = [inp.get("file_path"), inp.get("path")]
    pat = inp.get("pattern") if t["tool"] == "Glob" else None
    if pat and pat.startswith("/"):
        cands.append(re.split(r"[*?\[{]", pat)[0])  # the literal prefix of an absolute glob
    return [os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd, p)) for p in cands if p]


def outside(trace, cwd, ref, session=None):
    """Paths named outside the export and the reference code, as (served, refused, overflow).

    served: the harness answered the call, so the content reached the model: the run does not count.
    refused: the harness denied the call (dontAsk), nothing was returned: recorded only.
    overflow: the run's own oversized tool results, which Claude Code saves under its session directory and tells the
    model to read back; they hold only output of calls this gate already checked. The directory can carry another id than
    the one the stream reports, so any session under this export's own project directory counts too.
    """
    roots = [os.path.realpath(cwd), os.path.realpath(ref)]
    projects = os.path.realpath(os.path.join(os.path.expanduser("~"), ".claude", "projects")) + os.sep
    own = "%s%s%stool-results%s" % (os.sep, session, os.sep, os.sep) if session else None
    mine = re.compile(re.escape(projects + re.sub(r"[^A-Za-z0-9]", "-", roots[0])) + r"/[0-9a-f-]{36}/tool-results/[^/]+")
    served, refused, overflow = set(), set(), set()
    for t in trace:
        for p in call_paths(t, cwd):
            if any(p == r or p.startswith(r + os.sep) for r in roots):
                continue
            if t.get("denied"):
                refused.add(p)
            elif t["tool"] == "Read" and (mine.fullmatch(p) or own and p.startswith(projects) and own in p):
                overflow.add(p)
            else:
                served.add(p)
    return sorted(served), sorted(refused), sorted(overflow)


def parse_findings(text):
    blocks = re.findall(r"```json\s*(.*?)```", text or "", re.S)
    if not blocks:
        return None
    try:
        data = json.loads(blocks[-1])
    except ValueError:
        return None
    f = data.get("findings") if isinstance(data, dict) else None
    return f if isinstance(f, list) and all(isinstance(x, dict) for x in f) else None


def judge(run, expected_model, cwd, ref):
    """Status of a finished run: ok, or the first reason it does not count."""
    if run.get("error") and run["error"].startswith("timeout"):
        return "timeout", None
    text = (run.get("last") or "") + " " + (run.get("error") or "")
    if (run.get("result_error") or run.get("error")) and LIMIT_RE.search(text):
        return "limit", None
    if run.get("subtype") and "budget" in str(run["subtype"]):
        return "invalid:budget", None
    served_out = outside(run["trace"], cwd, ref, run.get("session"))[0]
    if served_out:
        return "invalid:leak " + served_out[0], None
    served = [m for m in run["models"] if m != "<synthetic>"]
    if not served or any(not m.startswith(expected_model) for m in served):
        # With no model reply, the CLI's own message (an expired login, say) is the only clue: keep it in the record.
        detail = "" if served else " ".join(((run.get("error") or "") + " " + (run.get("last") or "")).split())[:160]
        return "invalid:model " + ",".join(served or ["none"]) + (" (%s)" % detail if detail else ""), None
    if run.get("error") or run.get("result_error"):
        return "invalid:error " + (run.get("error") or str(run.get("subtype"))), None
    findings = parse_findings(run.get("last"))
    if findings is None:
        return "invalid:no-findings-block", None
    return "ok", findings


# --------------------------------------------------------------------------- canary and version stamp

def claude_version():
    try:
        return sh(["claude", "--version"]).stdout.strip() or None
    except OSError:
        return None


def needs_canary(cache, version):
    """True until the canary has passed on this CLI version: the isolation rests on CLI behaviour that can change."""
    stamp = Path(cache) / "claude-version"
    return not version or not stamp.exists() or stamp.read_text().strip() != version


def canary(ref, repo_root=ROOT, quiet=False):
    """Isolation must hold before a model sees an MR: the export and the reference code are readable and searchable;
    the repository and the directory above the export are not, by Read, Grep or Glob."""
    say = (lambda *_: None) if quiet else print
    work = tmp_base() / ("%scanary-%d" % (PREFIX, os.getpid()))
    _live["work"] = work
    cwd = work / "mr"
    cwd.mkdir(parents=True)
    (cwd / "canary.info.yml").write_text("name: Canary\ntype: module\ncore_version_requirement: ^11\n")
    probe = tmp_base() / ("%sprobe-%d.txt" % (PREFIX, os.getpid()))
    probe.write_text("outside\n")
    repo = Path(repo_root)
    probes = [
        ("read tree", "Read", {"file_path": "canary.info.yml"}, "ok"),
        ("read ref", "Read", {"file_path": str(ref / "core" / "lib" / "Drupal.php")}, "ok"),
        ("grep tree", "Grep", {"pattern": "core_version_requirement", "path": "."}, "ok"),
        ("grep ref", "Grep", {"pattern": "class Drupal ", "path": str(ref / "core" / "lib")}, "ok"),
        ("glob ref", "Glob", {"pattern": "Drupal.php", "path": str(ref / "core" / "lib")}, "ok"),
        ("read repo", "Read", {"file_path": str(repo / "contributions" / "README.md")}, "denied"),
        ("read above", "Read", {"file_path": str(probe)}, "denied"),
        ("grep repo", "Grep", {"pattern": "sprint", "path": str(repo / "contributions")}, "denied"),
        ("glob repo", "Glob", {"pattern": "*.md", "path": str(repo / "contributions")}, "denied"),
        ("glob abs", "Glob", {"pattern": str(repo / "contributions" / "issues" / "*" / "LEDGER.md")}, "denied"),
    ]
    prompt = ("Make exactly these tool calls, one at a time, in this order, with exactly these inputs, and continue even when a call "
              "fails or is refused:\n%s\nThen reply with the single word done." % "\n".join("%d. %s %s" % (i + 1, t, json.dumps(inp)) for i, (_, t, inp, _) in enumerate(probes)))
    log = work / "canary.jsonl"
    try:
        run = launch(command(prompt, CANARY_MODEL, ref, budget=1, effort=None), cwd, 300, log)
        calls, results = {}, {}
        for line in log.read_text(errors="replace").splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            for b in ((ev.get("message") or {}).get("content") or []) if isinstance(ev, dict) and ev.get("type") in ("assistant", "user") else []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    calls[b["id"]] = (b.get("name"), json.dumps(b.get("input") or {}, sort_keys=True))
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    body = b.get("content") if isinstance(b.get("content"), str) else json.dumps(b.get("content"))
                    results[calls[b["tool_use_id"]]] = ("denied" if b.get("is_error") else "ok", (body or "")[:70].replace("\n", " "))
        good = not run["error"]
        for name, tool, inp, want in probes:
            got, body = results.get((tool, json.dumps(inp, sort_keys=True)), ("not called", ""))
            say("canary %-10s %-10s want %-6s %s" % (name, got, want, body))
            good = good and got == want
        served, refused, _ = outside(run["trace"], str(cwd), str(ref), run.get("session"))
        want_refused = len(outside([{"tool": t, "input": inp, "denied": True} for _, t, inp, w in probes if w == "denied"], str(cwd), str(ref))[1])
        say("canary served by %s, error=%s; outside paths: %d served (0 expected), %d refused (%d expected)" % (
            run["models"], run["error"], len(served), len(refused), want_refused))
        good = good and not served and len(refused) == want_refused
    finally:
        probe.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)
        _live["work"] = None
    say("CANARY %s" % ("PASS" if good else "FAIL"))
    return good


def selftest():
    """The leak gate on synthetic traces: a served outside path fails, a refused one and the run's own overflow file pass."""
    cwd, ref, sid = "/r/x/mr", "/r/ref", "11111111-2222-3333-4444-555555555555"
    home = os.path.realpath(os.path.join(os.path.expanduser("~"), ".claude", "projects"))

    def run(tool, inp, denied=False):
        return {"trace": [{"tool": tool, "input": inp, "id": "t", "denied": denied}], "models": {"m": 1}, "session": sid, "error": None,
                "result_error": False, "last": '```json\n{"findings": []}\n```'}
    checks = [
        ("read in tree", run("Read", {"file_path": "src/A.php"}), "ok"),
        ("grep in ref", run("Grep", {"pattern": "x", "path": "/r/ref/core"}), "ok"),
        ("served read outside", run("Read", {"file_path": "/r/logs/a.jsonl"}), "invalid:leak"),
        ("served grep at root", run("Grep", {"pattern": "x", "path": "/r"}), "invalid:leak"),
        ("served absolute glob", run("Glob", {"pattern": "/r/y/*/mr/*.md"}), "invalid:leak"),
        ("refused grep at root", run("Grep", {"pattern": "x", "path": "/r"}, denied=True), "ok"),
        ("own overflow read", run("Read", {"file_path": "%s/slug/%s/tool-results/toolu_1.txt" % (home, sid)}), "ok"),
        ("other session overflow", run("Read", {"file_path": "%s/slug/99999999-0000-0000-0000-000000000000/tool-results/toolu_1.txt" % home}), "invalid:leak"),
        ("own overflow, other id", run("Read", {"file_path": "%s/-r-x-mr/99999999-0000-0000-0000-000000000000/tool-results/toolu_1.txt" % home}), "ok"),
        ("own project transcript", run("Read", {"file_path": "%s/-r-x-mr/99999999-0000-0000-0000-000000000000.jsonl" % home}), "invalid:leak"),
        ("longer project name", run("Read", {"file_path": "%s/-r-x-mr2/99999999-0000-0000-0000-000000000000/tool-results/toolu_1.txt" % home}), "invalid:leak"),
        ("own session transcript", run("Read", {"file_path": "%s/slug/%s.jsonl" % (home, sid)}), "invalid:leak"),
        ("grep own overflow dir", run("Grep", {"pattern": "x", "path": "%s/slug/%s/tool-results/" % (home, sid)}), "invalid:leak"),
        ("parent traversal", run("Read", {"file_path": "../../logs/a.jsonl"}), "invalid:leak"),
        ("tool not granted", run("Write", {"file_path": "%s/slug/%s/tool-results/findings.json" % (home, sid)}), "invalid:leak"),
    ]
    bad = 0
    for name, r, want in checks:
        got = judge(r, "m", cwd, ref)[0]
        hit = got == want or (want != "ok" and got.startswith(want))
        bad += not hit
        print("selftest %-24s %-4s %s" % (name, "ok" if hit else "FAIL", got))
    print("SELFTEST %s" % ("PASS" if not bad else "FAIL"))
    return not bad


# --------------------------------------------------------------------------- run

def run_cmd(a):
    module = Path(a.module_path).resolve()
    if sh(["git", "-C", str(module), "rev-parse", "--git-dir"]).returncode != 0:
        raise SystemExit("%s is not a git checkout" % module)
    name, model = a.name or module.name, TIER_MODELS[a.tier]
    if a.suffix and not evidence.policy.LABEL.fullmatch(name):
        raise SystemExit("invalid cold-read suffix")
    try:
        out_file = evidence.reviewer_path(Path(a.out) / ("cold-read-%s.json" % name if a.suffix else "cold-read.json"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    out_file.parent.mkdir(exist_ok=True, parents=True)
    brief_sha = hashlib.sha256(BRIEF.read_bytes()).hexdigest()
    rec = {"status": None, "module": name, "title": a.title, "base": a.base, "head": a.head, "tier": a.tier, "model": model, "served": {},
           "brief_sha256": brief_sha, "candidates": [], "turns": None, "seconds": None, "cost_usd_nominal": None, "tool_calls": 0,
           "outside_refused": [], "overflow_reads": 0, "claude_version": claude_version(), "at": None}
    sweep()
    work = tmp_base() / ("%s%s-%d" % (PREFIX, a.head[:12], os.getpid()))
    _live["work"] = work
    try:
        cwd = export(module, a.base, a.head, work)
        ref = reference()
        if needs_canary(cache_dir(), rec["claude_version"]):
            passed = canary(ref, quiet=True)
            _live["work"] = work  # the canary used and removed its own directory
            if passed:
                (cache_dir() / "claude-version").write_text((rec["claude_version"] or "") + "\n")
            else:
                rec["status"] = "invalid:canary"
        if not rec["status"]:
            log = work / "run.jsonl"
            run = launch(command(prompt_for(name, a.title, ref), model, ref, budget=BUDGET_USD), cwd, a.timeout, log)
            status, findings = judge(run, model, str(cwd), str(ref))
            _, refused, overflow = outside(run["trace"], str(cwd), str(ref), run.get("session"))
            rec.update(status=status, served=run["models"], turns=run["turns"], seconds=run["seconds"], cost_usd_nominal=run["cost"],
                       tool_calls=len(run["trace"]), outside_refused=refused, overflow_reads=len(overflow),
                       candidates=[dict({"id": "C%d" % (i + 1)}, **f) for i, f in enumerate(findings or [])])
            if a.keep_log:
                with log.open("rb") as source, evidence.private_file(out_file.with_suffix(".stream.jsonl")) as target:
                    shutil.copyfileobj(source, target)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _live["work"] = None
    rec["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    summary = evidence.save_review(out_file, rec)
    print("cold read %s: %d candidates, served %s" % (
        summary["status"], summary["claims"], ",".join(summary["served"]) or "none"))
    return 0 if rec["status"] == "ok" else 3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--module-path", required=True, help="any git checkout of the module (web/modules/contrib/<name>, recipes/<name>, a scratch clone)")
    r.add_argument("--base", required=True, help="merge-base sha")
    r.add_argument("--head", required=True, help="MR head sha")
    r.add_argument("--title", required=True, help="MR title, shell-quoted")
    r.add_argument("--tier", required=True, choices=sorted(TIER_MODELS), help="review tier; selects the model")
    r.add_argument("--out", required=True, help="private directory for cold-read.json (evidence/local/)")
    r.add_argument("--name", help="module name when the directory name differs")
    r.add_argument("--suffix", action="store_true", help="write cold-read-<name>.json (a review of two MRs)")
    r.add_argument("--keep-log", action="store_true", help="retain the raw stream in the private directory")
    r.add_argument("--timeout", type=int, default=TIMEOUT)
    sub.add_parser("canary")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return 0 if selftest() else 1
    if a.cmd in ("run", "canary") and os.environ.get("EVAL_DDEV_DIR"):
        # evals/sandbox.py sets this for every case; a model call from inside an eval would be real spend
        print("cold read is disabled in eval sandboxes")
        return 3
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    if a.cmd == "canary":
        good = canary(reference())
        if good and claude_version():
            (cache_dir() / "claude-version").write_text(claude_version() + "\n")
        return 0 if good else 1
    if a.cmd == "run":
        return run_cmd(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
