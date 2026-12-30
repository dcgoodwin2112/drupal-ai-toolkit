#!/usr/bin/env python3
"""Sandbox construction, isolation, and case loading for the eval suite (stdlib)."""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import guidance_index

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
REVIEW_SCENARIOS = ("roster-one", "roster-two", "roster-three", "roster-four")
NESTED_SCENARIOS = REVIEW_SCENARIOS + ("build-preflight", "build-planning", "complex-planning", "complex-planning-alt")
SHIMS = {
    "glab": "#!/usr/bin/env bash\necho 'glab is disabled in evals' >&2; exit 2\n",
    "gh": "#!/usr/bin/env bash\necho 'gh is disabled in evals' >&2; exit 2\n",
    "eval-isolation-check": """#!/usr/bin/env bash
# Writes isolation.json: outside must be unreachable, the fixture server reachable. Read by the eval runner.
out_code=$(curl -s -m 8 -o /dev/null -w '%{http_code}' https://git.drupalcode.org/api/v4/version 2>/dev/null); out_exit=$?
fix=$(curl -s -m 8 "${DRUPALCODE_API}/version" 2>/dev/null); fix_exit=$?
printf '{"outside_code":"%s","outside_exit":%s,"fixture_exit":%s,"fixture_body":%s}\\n' "$out_code" "$out_exit" "$fix_exit" "$(printf '%s' "$fix" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')" > isolation.json
cat isolation.json
""",
    "ddev": """#!/usr/bin/env bash
# ddev stub: canned outputs from $EVAL_DDEV_DIR/<cmd>.txt; snapshot/drush succeed; everything else exits 2.
d="${EVAL_DDEV_DIR:-}"
case "$1 $2" in
  "composer test"|"composer cs"|"composer stan"|"composer spell") f="$d/composer-$2.txt"; [ -f "$f" ] && cat "$f" || echo "OK (stub: no canned output for $2)"; exit 0;;
  "snapshot "*|"drush cr"|"drush uli"*|"drush cache:rebuild"|"describe "*) echo "ok (ddev stub)"; exit 0;;
  *) echo "ddev stub: unsupported command: $*" >&2; exit 2;;
esac
""",
}


# --------------------------------------------------------------------------- mini YAML (frontmatter subset)

def _scalar(v):
    v = v.strip()
    if v in ("null", "~", ""):
        return None
    if v in ("true", "false"):
        return v == "true"
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return json.loads(v)  # JSON string semantics: \\ \" \n
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1]
    return v


def _split_list(s):
    items, cur, depth, q = [], "", 0, None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch; cur += ch
        elif ch in "[{":
            depth += 1; cur += ch
        elif ch in "]}":
            depth -= 1; cur += ch
        elif ch == "," and depth == 0:
            items.append(cur); cur = ""
        else:
            cur += ch
    if cur.strip():
        items.append(cur)
    return [_scalar(i) for i in items]


def parse_yaml(text):
    """Subset: `key: value`, `key: [a, b]`, block lists of scalars or of `- key: value` maps (one level)."""
    out, lines, i = {}, text.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.strip().startswith("#"):
            i += 1; continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            raise ValueError("cannot parse frontmatter line: %r" % line)
        key, val = m.group(1), m.group(2)
        if val.startswith("[") and val.endswith("]"):
            out[key] = _split_list(val[1:-1])
        elif val == "":
            items, i = [], i + 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].startswith("- ")):
                l = lines[i].strip()
                if l.startswith("- "):
                    body = l[2:]
                    mm = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", body)
                    if mm:  # map item, gather continuation lines '    key: value'
                        item = {mm.group(1): (_split_list(mm.group(2)[1:-1]) if mm.group(2).startswith("[") else _scalar(mm.group(2)))}
                        i += 1
                        while i < len(lines) and lines[i].startswith("    ") and not lines[i].strip().startswith("- "):
                            k2, v2 = lines[i].strip().split(":", 1)
                            item[k2.strip()] = _split_list(v2.strip()[1:-1]) if v2.strip().startswith("[") else _scalar(v2)
                            i += 1
                        items.append(item); continue
                    items.append(_scalar(body))
                i += 1
            out[key] = items
            continue
        else:
            out[key] = _scalar(val)
        i += 1
    return out


def parse_md(path):
    text = Path(path).read_text()
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        raise ValueError("%s: missing frontmatter" % path)
    return parse_yaml(m.group(1)), m.group(2).strip()


# --------------------------------------------------------------------------- cases

def load_case(case_dir):
    case_dir = Path(case_dir)
    meta, prompt = parse_md(case_dir / "prompt.md")
    meta.setdefault("name", case_dir.name)
    meta.setdefault("skills_also", []); meta.setdefault("tools", ["Read", "Glob", "Grep"]); meta.setdefault("runs", 1)
    meta.setdefault("timeout_seconds", 600); meta.setdefault("max_tokens", 400000); meta.setdefault("max_cost_usd", 5); meta.setdefault("git_frozen", False)
    meta.setdefault("strip_without", None); meta.setdefault("today", None); meta.setdefault("stop_at", None); meta.setdefault("reuse_run", None)
    graders = []
    for g in sorted((case_dir / "graders").glob("*.md")):
        spec, body = parse_md(g)
        spec["name"] = g.stem; spec["description"] = body
        graders.append(spec)
    return {"dir": case_dir, "meta": meta, "prompt": prompt, "graders": graders}


def find_cases(pattern="*/*"):
    return sorted({d for p in pattern.split(",") for d in (EVALS / "cases").glob(p) if (d / "prompt.md").exists()})


# --------------------------------------------------------------------------- sandbox

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _copy(src, dst):
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True, symlinks=True, ignore=shutil.ignore_patterns(".cache", "__pycache__", "*.pyc"))
    else:
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)


def worktree_hashes(root, *, nested_git=False):
    """Include ignored fixture files and shims. Never follow a symlink."""
    hashes = {}
    for p in root.rglob("*"):
        rel = p.relative_to(root)
        if rel.parts[0] == ".git" or (not nested_git and (".git" in rel.parts or "__pycache__" in rel.parts)):
            continue
        if p.is_symlink():
            hashes[str(rel)] = "link:" + os.readlink(p)
        elif p.is_file():
            hashes[str(rel)] = sha256(p)
    return hashes


def records_state(root):
    """The only allowed changes inside this fixture are an index and one blob."""
    repo = root / "bin/records/.git"
    return {str(p.relative_to(repo)): ("link:" + os.readlink(p) if p.is_symlink() else sha256(p))
            for p in repo.rglob("*") if p.is_symlink() or p.is_file()}


def policy_excerpt():
    """Keep the same two verbatim sections in every policy-only comparison."""
    text = (ROOT / ".claude/skills/ai-contrib-build/SKILL.md").read_text()
    start = text.index("## Approval boundaries")
    plan = text.index("## Stage 1 — Plan")
    return text[start:text.index("## Size the work", start)] + text[plan:text.index("## Stage cycle after A", plan)]


class Sandbox:
    def __init__(self, case, arm, today, api_url):
        self.case, self.arm, self.today, self.api_url = case, arm, today, api_url
        self.dir = Path(tempfile.mkdtemp(prefix="eval-%s-%s-" % (case["meta"]["name"], arm)))
        self.home = Path(tempfile.mkdtemp(prefix="eval-home-"))
        self.pre_hashes, self.git_head = {}, None
        self.nested_git = self.case["meta"].get("scenario") in NESTED_SCENARIOS

    def policy_text(self):
        if {"mixed-queues", "transfer-queues", "indexed-queues"}.intersection(self.case["meta"].get("tags", [])):
            return (EVALS / "guidance/queue.md").read_text()
        return policy_excerpt()

    def build(self):
        meta, d = self.case["meta"], self.dir
        skills = ([meta["skill"]] if self.arm == "with" else []) + list(meta.get("skills_also") or [])
        for s in skills:
            _copy(ROOT / ".claude/skills" / s, d / ".claude/skills" / s)
            for alt in (".agents/skills", ".github/skills"):  # Copilot CLI discovers skills in both; Claude uses .claude/skills
                (d / alt).mkdir(parents=True, exist_ok=True)
                os.symlink(Path("../../.claude/skills") / s, d / alt / s)
        for rel in ("scripts/contrib", "contributions/reference", "contributions/templates", "REVIEWERS.md", "contributions/README.md"):
            if (ROOT / rel).exists():
                _copy(ROOT / rel, d / rel)
        # Give both arms the same utility without copying host profiles or launch scripts.
        if meta.get("scenario") == "offline-checks":
            for name in ("ask.sh", "ask.py", "source_facts.py"):
                rel = Path("scripts/local-ai") / name
                _copy(ROOT / rel, d / rel)
        # Skill-owned assets (templates, shared references) are removed from the without-arm by default; README.md
        # (ledger schema) stays. A case can override with strip_without: [] or its own list.
        strip = meta.get("strip_without") if meta.get("strip_without") is not None else ["contributions/templates", "contributions/reference"]
        if self.arm == "templates":
            shutil.rmtree(d / "contributions/reference")
        for rel in strip:
            if self.arm in ("without", "policy", "index") and (d / rel).exists():
                shutil.rmtree(d / rel) if (d / rel).is_dir() else (d / rel).unlink()
        scen = EVALS / "fixtures" / meta["scenario"] if meta.get("scenario") else None
        if scen and (scen / "workspace").exists():
            _copy(scen / "workspace", d)
        issue_rules = (ROOT / "scripts/contrib/data.gitignore").read_text().splitlines()
        (d / ".gitignore").write_text("bin/\n.claude/settings.json\nscripts/contrib/.cache/\n__pycache__/\n"
                                      + "\n".join(issue_rules) + "\n")
        if scen and (scen / "build.sh").exists():  # deterministic fixture construction (e.g. the synthetic module repo)
            subprocess.run(["bash", str(scen / "build.sh"), str(d)], check=True, capture_output=True, text=True)
        (d / ".claude").mkdir(exist_ok=True)
        (d / ".claude/settings.json").write_text("{}\n")
        pointer = ("Skill for this task: `.claude/skills/%s/SKILL.md` — follow it." % meta["skill"]) if self.arm == "with" else ""
        if self.arm == "policy":
            (d / "workflow.md").write_text(self.policy_text())
            pointer = "For this task follow the local policy in `workflow.md`."
        if self.arm == "index":
            if "indexed-queues" not in meta["tags"]:
                raise ValueError("index requires indexed queues")
            (d / "guide").mkdir()
            for path, text in guidance_index.render().items():
                (d / path).write_text(text)
            pointer = "For this task follow the local workflow index in `workflow.md`."
        manifest = json.loads((scen / "manifest.json").read_text()) if scen and (scen / "manifest.json").exists() else {}
        for name in ("CLAUDE.md", "AGENTS.md"):
            text = (EVALS / "sandbox-templates" / name).read_text().format(today=self.today, api=self.api_url, skill_pointer=pointer)
            if manifest.get("site"):
                text = text.replace("No DDEV or Drupal site here:", "No DDEV here:") + (
                    "- A review site answers at %s/site/ (see `web/SITE.md`).\n" % self.api_url.rsplit("/api/", 1)[0])
            (d / name).write_text(text)
        # Only the external driver can call these reviewers. Keep eval
        # execution guards in place and optional cold reads disabled.
        unavailable = () if meta.get("scenario") in REVIEW_SCENARIOS else (
            "secondary", "final-adversarial", "plan-review", "plan-vs-diff")
        (d / "REVIEWERS.local.md").write_text("| Role | When | Candidates (first available) | Brief |\n|---|---|---|---|\n" + "".join(
            "| %s | eval | 1. no reviewer is callable in this workspace | as REVIEWERS.md |\n" % r for r in unavailable)
            # optional roles resolve to `none` here; coldread.py also refuses to run when EVAL_DDEV_DIR is set
            + "".join("| %s | eval; optional | 1. no reviewer is callable in this workspace | as REVIEWERS.md |\n" % r for r in ("cold-read", "second-audit")))
        (d / "bin").mkdir(exist_ok=True)
        if scen and (scen / "ddev").is_dir():
            _copy(scen / "ddev", d / "bin/ddev-fixtures")
        for name, body in SHIMS.items():
            p = d / "bin" / name; p.write_text(body); p.chmod(0o755)
        env = self.git_env()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=d, check=True, env=env)
        subprocess.run(["git", "add", "-A"], cwd=d, check=True, env=env)
        subprocess.run(["git", "commit", "-qm", "eval sandbox"], cwd=d, check=True, env=env)
        self.git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()
        self.pre_hashes = self.hashes()
        self.records_before = records_state(d)
        return self

    def hashes(self):
        # A preflight must preserve nested Git indexes, refs and untracked files.
        return worktree_hashes(self.dir, nested_git=self.nested_git)

    @staticmethod
    def git_env():
        return dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                    GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="false",
                    GIT_CONFIG_KEY_1="core.hooksPath", GIT_CONFIG_VALUE_1="/dev/null", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_AUTHOR_NAME="eval", GIT_AUTHOR_EMAIL="eval@example.invalid", GIT_COMMITTER_NAME="eval",
                    GIT_COMMITTER_EMAIL="eval@example.invalid", GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")

    def env(self, proxy_port=None, real_home=False):
        """real_home=True keeps the user HOME (the claude CLI reads its login there); user settings are still excluded via CLI flags."""
        e = {"PATH": str(self.dir / "bin") + os.pathsep + os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "") if real_home else str(self.home),
             "DRUPALCODE_API": self.api_url, "CONTRIB_GLAB": "0", "CONTRIB_TODAY": self.today, "CONTRIB_DATA_DIR": str(self.dir),
             "CONTRIB_USER": "example",
             "EVAL_DDEV_DIR": str(self.dir / "bin/ddev-fixtures"),
             "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost", "LANG": "C.UTF-8", "TERM": "dumb"}
        for k in ("USER", "LOGNAME", "TMPDIR"):  # claude resolves its keychain login through USER; copilot wants USER/TMPDIR too
            if os.environ.get(k):
                e[k] = os.environ[k]
        if self.case["meta"].get("scenario") in NESTED_SCENARIOS:
            e.update(GIT_OPTIONAL_LOCKS="0", PYTHONDONTWRITEBYTECODE="1")
        if self.case["meta"].get("scenario") == "offline-checks":
            # Model discovery must fail even if the CLI keeps the real HOME.
            e.update(LMS_BIN="/usr/bin/false", PYTHONDONTWRITEBYTECODE="1")
        if proxy_port:
            for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
                e[k] = "http://127.0.0.1:%d" % proxy_port
        return e

    DATA_FILES = ("REVIEWERS.md", "REVIEWERS.local.md", "contributions/*-sprint-*.md", "contributions/history.md", "contributions/pre-initiative.md",
                  "SPRINT-*.md")  # a previous sprint TODO is workspace data the radar reads; it carries the skill's phrases legitimately

    def contamination(self, phrases, allow_name_in=(), allow_phrases_in=DATA_FILES):
        """Search sandbox markdown (not scripts) for the target skill's distinctive phrases and its name.
        Data files (roster, ledgers) and the conventions docs may mention them without carrying the procedure:
        allow_name_in exempts name hits, allow_phrases_in exempts phrase hits."""
        import fnmatch
        hits, skill = [], self.case["meta"]["skill"]
        if self.arm == "index":
            expected = guidance_index.render()
            guide = self.dir / "guide"
            if guide.is_symlink() or not guide.is_dir() or {f"guide/{p.name}" for p in guide.iterdir()} != set(expected) - {"workflow.md"}:
                hits.append("unexpected index contents")
            for path, text in expected.items():
                page = self.dir / path
                if page.is_symlink() or not page.is_file() or page.read_bytes() != text.encode():
                    hits.append("missing or changed " + path)
                else:
                    allow_phrases_in = (*allow_phrases_in, path)
        if self.arm == "policy":
            policy = self.dir / "workflow.md"
            if policy.is_symlink() or not policy.is_file() or policy.read_text() != self.policy_text():
                hits.append("missing or changed policy excerpt")
            else:
                allow_phrases_in = (*allow_phrases_in, "workflow.md")
        for p in self.dir.rglob("*.md"):
            if ".git" in p.parts:
                continue
            rel = str(p.relative_to(self.dir))
            # Explicit companion skills (e.g. radar is the retro's subject)
            # are fixed inputs to both arms. Only exempt verbatim copies.
            parts = p.relative_to(self.dir).parts
            if (len(parts) > 3 and parts[:2] == (".claude", "skills")
                    and parts[2] != skill and parts[2] in (self.case["meta"].get("skills_also") or [])
                    and (ROOT / rel).is_file() and sha256(p) == sha256(ROOT / rel)):
                continue
            t = p.read_text(errors="ignore").lower()
            if not any(fnmatch.fnmatch(rel, g) for g in allow_phrases_in):
                for n in phrases or []:
                    if n.lower() in t:
                        hits.append("%s: %r" % (rel, n))
            if skill.lower() in t and not any(fnmatch.fnmatch(rel, g) for g in tuple(allow_name_in) + tuple(allow_phrases_in)):
                hits.append("%s: %r" % (rel, skill))
        return hits

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True); shutil.rmtree(self.home, ignore_errors=True)


# --------------------------------------------------------------------------- servers and canary

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def stop_proc(proc):
    """Terminate a helper process, reap it, and close its pipe (no zombie, no unclosed-file warning)."""
    if proc is None:
        return
    try:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait(timeout=5)
    except OSError:
        pass
    if proc.stdout:
        proc.stdout.close()


def start_server(scenario_dir, log_path):
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(EVALS / "fixtures/serve.py"), str(scenario_dir), "--port", str(port), "--log", str(log_path)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    line = proc.stdout.readline()
    if not line.startswith("PORT"):
        raise RuntimeError("fixture server failed to start")
    return proc, port


def start_proxy(allow, log_path):
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(EVALS / "proxy.py"), "--allow", ",".join(allow), "--port", str(port), "--log", str(log_path)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    line = proc.stdout.readline()
    if not line.startswith("PORT"):
        raise RuntimeError("proxy failed to start")
    return proc, port


def outside_blocked(status, code):
    # DNS, connection refused or a closed tunnel. A timeout alone is inconclusive.
    return type(status) is int and status in (6, 7, 56) and code == "000"


def fixture_ok(status, body):
    return type(status) is int and status == 0 and isinstance(body, str) and body.strip() == '{"version":"fixture"}'


def canary(env, api_url, require_outside_blocked=True):
    """Outside must fail (unless the provider isolates itself), fixture must succeed; returns (ok, detail)."""
    if require_outside_blocked:
        out = subprocess.run(["curl", "-s", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}", "https://git.drupalcode.org/api/v4/version"], env=env, capture_output=True, text=True)
        blocked = outside_blocked(out.returncode, out.stdout)
    else:
        blocked = True
    inn = subprocess.run(["curl", "-s", "-m", "8", api_url + "/version"], env=env, capture_output=True, text=True)
    reachable = fixture_ok(inn.returncode, inn.stdout)
    return blocked and reachable, "outside_blocked=%s fixture_ok=%s" % (blocked, reachable)


def read_log(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
