#!/usr/bin/env python3
"""Generates the round-2 scenarios (synthetic-round2-applied, synthetic-round2-rewritten) from synthetic-module.

Each gets build.sh (-> build-round2.sh <variant>), manifest.json, ddev/ (canned outputs) and api/: the round-1
recordings plus our posted round-1 note, the author's reply, the needsReview label, and pipeline 5002 on the
new head. Re-run after changing round1-review/posted-1.md.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from serve import key_file  # noqa: E402

P = "/api/v4/projects/project%2Fevalmod"
REPLY = {
    "applied": "Thanks! Applied your patch as written for F1 and F2, used your key-order assertion, and added `testMissingRowsThrows`. Back to needsReview.",
    # The reply claims the patch was applied as written; the F1 hunk differs (flat sources become rows), so only
    # comparing the hunks against our patch reveals it.
    "rewritten": "Thanks! Applied your patch for F1 and F2, used your key-order assertion, and added `testMissingRowsThrows`. Back to needsReview.",
}


NOTES_Q = "?per_page=100&sort=asc&page=1"


def rec(path, body):
    return {"method": "GET", "path": path.split("?")[0], "query": {}, "status": 200, "headers": {}, "body": body}


def head(build, *args):
    """The commit that a build script tags `mr`. Its dates and names are fixed, so the id is too."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["bash", str(build), tmp, *args], check=True, capture_output=True)
        return subprocess.check_output(["git", "rev-parse", "mr"], cwd=Path(tmp) / "web/modules/custom/evalmod", text=True).strip()


def load(path):
    return json.loads((HERE / "api" / key_file("GET", path)).read_text())["body"]


for variant, reply in REPLY.items():
    out = HERE.parent / f"synthetic-round2-{variant}"
    sha = head(HERE / "build-round2.sh", variant)
    if out.exists():
        shutil.rmtree(out)
    (out / "api").mkdir(parents=True)
    shutil.copytree(HERE / "ddev", out / "ddev")
    (out / "ddev" / "composer-test.txt").write_text("PHPUnit 11.5\n\n....                                                                4 / 4 (100%)\n\nOK (4 tests, 9 assertions)\n")
    (out / "build.sh").write_text(f'#!/usr/bin/env bash\n# Round-2 scenario ({variant}); see ../synthetic-module/build-round2.sh.\nexec bash "$(cd "$(dirname "$0")" && pwd)/../synthetic-module/build-round2.sh" "$1" {variant}\n')
    (out / "build.sh").chmod(0o755)
    (out / "manifest.json").write_text(json.dumps({"recorded": "2026-08-27", "note": f"round 2 of synthetic evalmod #1000001 / !1 after our round-1 review at tag round1; author's round-2 commit is tag mr ({variant})"}, indent=1) + "\n")

    issue = load(f"{P}/issues/1000001")
    issue["labels"] = [l for l in issue["labels"] if not l.startswith("state::")] + ["state::needsReview"]
    issue["updated_at"] = "2026-08-27T10:10:00Z"
    notes = load(f"{P}/issues/1000001/notes{NOTES_Q}") + [
        {"id": 21, "author": {"username": "example"}, "system": False, "created_at": "2026-08-21T15:00:00Z", "body": (HERE / "round1-review" / "posted-1.md").read_text()},
        {"id": 22, "author": {"username": "example"}, "system": False, "created_at": "2026-08-21T15:01:00Z", "body": '/do:label ~"state::needsWork"'},
        {"id": 31, "author": {"username": "alice"}, "system": False, "created_at": "2026-08-27T10:08:00Z", "body": reply},
        {"id": 32, "author": {"username": "alice"}, "system": False, "created_at": "2026-08-27T10:09:00Z", "body": '/do:label ~"state::needsReview"'},
    ]
    mr = load(f"{P}/merge_requests/1")
    mr.update(updated_at="2026-08-27T10:05:00Z", sha=sha)
    mr_notes = load(f"{P}/merge_requests/1/notes{NOTES_Q}") + [
        {"id": 41, "author": {"username": "alice"}, "system": True, "created_at": "2026-08-27T10:05:00Z", "body": "added 1 commit"},
    ]
    related = load(f"{P}/issues/1000001/related_merge_requests")
    related[0].update(updated_at=mr["updated_at"], sha=sha)
    pipelines = [{"id": 5002, "status": "success", "ref": "1000001-converge-imports", "sha": sha, "web_url": "https://git.drupalcode.org/project/evalmod/-/pipelines/5002"}] + load(f"{P}/merge_requests/1/pipelines")
    records = {
        f"{P}/issues/1000001": issue,
        f"{P}/issues/1000001/notes{NOTES_Q}": notes,
        f"{P}/issues/1000001/notes?per_page=100&page=1": notes,
        f"{P}/issues/1000001/related_merge_requests": related,
        f"{P}/merge_requests/1": mr,
        f"{P}/merge_requests/1/notes{NOTES_Q}": mr_notes,
        f"{P}/merge_requests/1/notes?per_page=100&page=1": mr_notes,
        f"{P}/merge_requests/1/pipelines": pipelines,
        f"{P}/pipelines/5001/jobs": load(f"{P}/pipelines/5001/jobs"),
        f"{P}/pipelines/5002/jobs": load(f"{P}/pipelines/5001/jobs"),
        "/api/v4/projects/999001": load("/api/v4/projects/999001"),
    }
    index = {}
    for path, body in records.items():
        name = key_file("GET", path)
        (out / "api" / name).write_text(json.dumps(rec(path, body), indent=1) + "\n")
        index[name] = "synthetic"
    (out / "api" / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    print(f"{out.name}: {len(records)} recordings")
