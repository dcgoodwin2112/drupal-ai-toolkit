#!/usr/bin/env python3
"""Local release audit. Print counts only. See README.md for coverage and limits."""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
LOCAL = (".contrib-data", ".contrib-data-dir", "contributions", "evals/results", "scripts/contrib/.cache",
         "scripts/local-ai/golden-set/results", "research", "presentations")
MAX_MEMBER_BYTES = 64 * 1024 * 1024
PRIVACY = {
    "email": rb"[\w.+-]{1,80}@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,24}\b",
    "home-path": rb"(?<![\w/])(?:/(?:Users|home)/[\w.-]+/|[a-z]:\\+Users\\+[^\\\r\n]+\\+)",
    "user-record": rb'"(?:username|public_email|author_email|committer_email|avatar_url)"\s*:\s*"[^"]+',
    "document-author": rb"<(?:dc:creator|cp:lastModifiedBy)>[^<]+|/Author\s*[(<]",
    "private-network": rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "phone": rb"(?<!\w)(?:\+1[ .-]?)?(?:\(\d{3}\)[ .-]?|\d{3}[ .-])\d{3}[ .-]\d{4}\b",
}
# Supplement the provider signatures with data often captured in Drupal diagnostics.
SENSITIVE = {
    "auth-header": rb"(?:authorization\s*:\s*(?:basic|bearer)|private-token:)\s+[a-z0-9._~+/=-]{12,}",
    "session-cookie": rb"\b(?:S?SESS[a-z0-9_-]{10,}|_gitlab_session|sessionid)=[a-z0-9%._+-]{12,}",
    "url-password": rb"\b(?:https?|postgres(?:ql)?|mysql|redis)://[^\s/:@]+:[^\s/@]{5,}@",
    "key-assignment": rb'''\b(?:[a-z0-9_]*(?:api_key|access_token|client_secret|private_token)|password)["']?\s*[:=]\s*["']?[a-z0-9_+./=-]{14,}''',
}
PRIVATE_PATH = re.compile(
    r"^(?:contributions/(?:issues/|reviews/|runs/|\d{4}-sprint-|history\.md|pre-initiative\.md)"
    r"|\.contrib-data(?:-dir|/)|\.contrib-replay-|profile/|scripts/contrib/\.cache/"
    r"|\.claude/skills/ai-sprint-radar/reference/(?:expertise|changelog)\.md"
    r"|SPRINT-\d+-TODO\.md|research/|presentations/|archive/|evals/results/)"
)
RISK_NAME = re.compile(r"(^|/)(?:\.env(?:\..*)?|auth\.json|id_rsa|id_ed25519|[^/]+\.(?:key|pem|p12|pfx|sql|kdbx))$", re.I)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def paths(*args):
    return [os.fsdecode(p) for p in git("ls-files", "-z", *args).split(b"\0") if p]


def patterns(terms_file):
    terms = set()
    for key in ("user.name", "user.email"):
        result = subprocess.run(["git", "config", "--get", key], cwd=ROOT, capture_output=True)
        if result.returncode == 0:
            terms.add(result.stdout.strip())
    terms.add(Path.home().name.encode())
    if terms_file:
        terms.update(line.strip() for line in terms_file.read_bytes().splitlines()
                     if not line.lstrip().startswith(b"#"))
    rules = {**PRIVACY, **SENSITIVE}
    literals = sorted(re.escape(t) for t in terms if len(t) >= 3)
    if literals:
        rules["personal-term"] = b"|".join(literals)
    return {name: re.compile(expr, 0 if name == "home-path" else re.I) for name, expr in rules.items()}


def current_files(scope, include_local):
    if scope in ("all", "worktree"):
        for name in paths("--cached", "--others", "--exclude-standard"):
            path = ROOT / name
            if not path.parent.resolve().is_relative_to(ROOT):
                raise ValueError("linked parent outside working tree")
            if path.is_symlink():
                yield "worktree", name, os.fsencode(os.readlink(path))
            elif path.is_file():
                yield "worktree", name, path.read_bytes()
            elif path.exists():
                raise ValueError("unexpected file type")
    if include_local:
        for name in paths("--others", "--ignored", "--exclude-standard", "--", *LOCAL):
            path = ROOT / name
            if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts:
                yield "ignored", name, path.read_bytes()
    if scope in ("all", "staged"):
        changed = git("diff", "--cached", "--no-renames", "--name-only", "-z", "--diff-filter=ACMT")
        for name in changed.split(b"\0"):
            if name:
                yield "staged", os.fsdecode(name), git("show", ":" + os.fsdecode(name))


def check_origin():
    refs = git("ls-remote", "--refs", "origin").splitlines()
    local = set(git("rev-list", "--all", "--objects", "--no-object-names").splitlines())
    if not refs or any(line.split(b"\t")[0] not in local for line in refs):
        raise ValueError("origin has missing objects")
    return len(refs)


def history(counts):
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("shallow checkout")
    if git("replace", "-l").strip():
        raise ValueError("replace refs")
    git("fsck", "--connectivity-only", "--no-dangling", "--no-progress")
    counts["reachable_commits"] = int(git("rev-list", "--all", "--count"))
    names = {}
    for line in git("rev-list", "--objects", "--all").splitlines():
        oid, _, path = line.partition(b" ")
        names[oid] = os.fsdecode(path)
    refs = git("for-each-ref", "--format=%(refname)")
    yield "refs", "ref-names", refs
    # Include orphaned and reflog-only objects too. One representative path per blob.
    with subprocess.Popen(["git", "cat-file", "--batch-all-objects", "--batch"],
                          stdout=subprocess.PIPE, cwd=ROOT) as proc:
        for header in proc.stdout:
            oid, kind, size = header.split()
            data = proc.stdout.read(int(size))
            if len(data) != int(size) or proc.stdout.read(1) != b"\n":
                raise ValueError("incomplete object")
            if kind == b"tree":
                # Raw tree entries are mode, space, filename, NUL, then a binary object ID.
                parts, pos = [], 0
                while pos < len(data):
                    end = data.index(b"\0", pos)
                    parts.append(data[pos:end].split(b" ", 1)[1])
                    pos = end + len(oid) // 2 + 1
                data = b"\n".join(parts)
            scope = ("history-" if oid in names else "unreachable-") + kind.decode()
            label = oid.decode() + (" " + names[oid] if names.get(oid) else "")
            yield scope, label, data
        if proc.wait():
            raise ValueError("git object read failed")


class Audit:
    def __init__(self, rules, scratch):
        self.rules = rules
        self.scratch = scratch
        self.files = []
        self.counts = Counter()
        self.findings = []

    def record(self, scope, path, category, rule, line=0):
        self.findings.append(dict(scope=scope, path=path, category=category, rule=rule, line=line))

    def inspect(self, scope, label, data, depth=0):
        self.counts[scope] += 1
        name = label.partition(" ")[2] if scope.endswith("-blob") else label
        # Old recorded fixtures were replaced in place by synthetic scenarios.
        if PRIVATE_PATH.search(name) or (scope.endswith("-blob") and
                                         name.startswith(("evals/fixtures/sprint17-", "evals/fixtures/smoke/"))):
            self.record(scope, label, "boundary", "personal-records")
        if RISK_NAME.search(name):
            self.record(scope, label, "boundary", "sensitive-filename")
        if b"\0" in data[:8192] or data.startswith(b"%PDF-"):
            self.record(scope, label, "manual", "binary-or-document")
        for rule, regex in self.rules.items():
            category = "sensitive" if rule in SENSITIVE else "privacy"
            match = regex.search(data)
            if match:
                self.record(scope, label, category, rule, data.count(b"\n", 0, match.start()) + 1)
            if regex.search(os.fsencode(name)):
                self.record(scope, label, category, rule + "-in-path")
        # Neutral filenames avoid ignore rules for source paths. No links or archive
        # filenames are materialized. The entire scratch directory is owner-only.
        number = len(self.files)
        self.files.append((scope, label))
        (self.scratch / f"{number}.txt").write_bytes(data)
        if data.startswith(b"PK\x03\x04") and depth < 2:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_MEMBER_BYTES:
                    raise ValueError("archive exceeds limit")
                for item in archive.infolist():
                    if not item.is_dir():
                        self.inspect("archive-" + scope, label + "!" + item.filename,
                                     archive.read(item), depth + 1)

    def gitleaks(self, exe, mode, *args):
        # Never print raw JSON, stderr, matches, secret values, author or commit messages.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITLEAKS_")}
        config = self.scratch.parent / "default.toml"
        config.write_text("[extend]\nuseDefault = true\n")
        cmd = [exe, mode, "--no-banner", "--redact=100", "--ignore-gitleaks-allow",
               "--config", str(config),
               "--gitleaks-ignore-path", str(self.scratch), "--report-format", "json",
               "--report-path", "-", "--exit-code", "42", *args]
        result = subprocess.run(cmd, cwd=self.scratch.parent, env=env, capture_output=True)
        if result.returncode not in (0, 42):
            raise RuntimeError("gitleaks failed")
        rows = json.loads(result.stdout)
        if not isinstance(rows, list) or bool(rows) != (result.returncode == 42):
            raise ValueError("invalid scan result")
        for row in rows:
            if mode == "dir":
                scope, label = self.files[int(Path(row["File"]).stem)]
            else:
                scope, label = "git-patch", row["Commit"] + " " + row["File"]
            self.record(scope, label, "gitleaks", row["RuleID"], row["StartLine"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("all", "history", "worktree", "staged"), default="all")
    parser.add_argument("--include-local", action="store_true", help="include ignored project records")
    parser.add_argument("--check-origin", action="store_true", help="verify advertised refs, no fetch")
    parser.add_argument("--terms", type=Path, help="additional private literal terms, one per line")
    parser.add_argument("--report", type=Path, help="new private JSON file outside this repository")
    args = parser.parse_args()
    full = args.scope in ("all", "history")
    if (args.check_origin and not full) or (args.include_local and args.scope not in ("all", "worktree")):
        parser.error("options are incompatible with this scope")
    if args.report and (args.report.resolve().is_relative_to(ROOT) or args.report.exists()):
        parser.error("choose a new report path outside the repository")
    exe = shutil.which("gitleaks")
    if not exe:
        parser.error("Gitleaks is required on PATH. See scripts/privacy/README.md")
    os.umask(0o077)
    version = subprocess.run([exe, "version"], capture_output=True, check=True).stdout.decode().strip()
    if not re.fullmatch(r"v?8\.\d+\.\d+", version):
        parser.error("expected Gitleaks v8 with a release version")
    if git("ls-files", "-u"):
        parser.error("resolve the unmerged index before scanning")
    if Path(tempfile.gettempdir()).resolve().is_relative_to(ROOT):
        parser.error("use a temporary directory outside the working tree")
    with tempfile.TemporaryDirectory(prefix="privacy-audit-") as tmp:
        scratch = Path(tmp) / "inputs"
        scratch.mkdir()
        audit = Audit(patterns(args.terms), scratch)
        if args.check_origin:
            audit.counts["origin_refs_checked"] = check_origin()
        if full:
            for entry in history(audit.counts):
                audit.inspect(*entry)
            audit.gitleaks(exe, "git", "--log-opts=--all --full-history -m --root", str(ROOT))
        for entry in current_files(args.scope, args.include_local):
            audit.inspect(*entry)
        if audit.files:
            audit.gitleaks(exe, "dir", str(scratch))
    totals = Counter(row["category"] for row in audit.findings)
    summary = dict(scope=args.scope, gitleaks=version, counts=audit.counts, flags=totals,
                   git_rules=Counter(x["rule"] for x in audit.findings if x["scope"] == "git-patch"),
                   custom_terms=bool(args.terms), include_local=args.include_local)
    if args.report:
        with args.report.open("x", encoding="utf-8") as out:
            json.dump(dict(summary=summary, findings=audit.findings), out, indent=1)
            out.write("\n")
    print(json.dumps(summary, sort_keys=True))
    return int(bool(audit.findings))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        # Subprocess errors and exceptions can contain private data.
        print(f"Audit incomplete ({type(exc).__name__}). No clean verdict.", file=sys.stderr)
        sys.exit(2)
