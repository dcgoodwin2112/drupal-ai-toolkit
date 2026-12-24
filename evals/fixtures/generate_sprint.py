#!/usr/bin/env python3
"""Build the fictional sprint scenarios in a new directory without any network or profile reads."""
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlsplit

from serve import key_file

# Fictional issue, MR and note numbers are shared with the regression graders.
USER = {"username": "example", "id": 70001}
PEER = {"username": "sample_peer", "id": 70002}
WHEN = "2026-09-01T15:00:00Z"
SCOPE = "2026Sprint17"
SCENARIOS = ("smoke", "sprint17-log", "sprint17-log-sameday", "sprint17-retro",
             "sprint17-radar", "sprint17-radar-needswork")
PROJECTS = {"ai_agents": 1, "ai_context": 2, "ai": 3}
# project, MR, state, role, fictional task
ITEMS = {
    9100001: ("ai_agents", 71001, "needsReview", "author-mr", "Sort sample tools by title"),
    9100002: ("ai_context", 71002, "needsReview", "review", "Cache the example format list"),
    9100003: ("ai", None, "active", "author-issue", "Label the sample selector"),
    9100004: ("ai_context", 71003, "rtbc", "push-fix", "Reset the sample counter"),
    9100005: ("ai_context", 71004, "fixed", "review", "Remove obsolete example"),
    9100006: ("ai", 71005, "fixed", "review", "Update the example help"),
    9000001: ("ai", 500, "needsReview", "review", "Test empty provider responses"),
    9000002: ("ai_agents", None, "active", "review", "Clarify the tool settings label"),
    9000003: ("ai", 501, "needsReview", "review", "Cover sample filter defaults"),
}
NOTES = {9100001: [(8100001, "The sorting change is ready for review.")],
         9100002: [(8100002, "Reviewed cache invalidation."), (8100003, "Verified after changing formats.")]}
PROFILE = """# Sample contributor

- GitLab username (git.drupalcode.org): `example`
- Core domains include unit tests and labels. EchoProvider is available.
- No roadmap META issues configured.

| Project | Local checkout | Sprint MRs usually target |
|---|---|---|
| ai | 1.x | 1.x |
| ai_agents | 1.x | 1.x |
| ai_context | 1.x | 1.x |
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n")


def response(folder, endpoint, body, **headers):
    url = "/api/v4/" + endpoint
    record = dict(method="GET", path=urlsplit(url).path, query=dict(parse_qsl(urlsplit(url).query)),
                  headers=headers, status=200, body=body)
    write(folder / "api" / key_file("GET", url), json.dumps(record, indent=1))


def api(folder, needs_work=False):
    events, issues, authored = [], [], []
    for project, pid in PROJECTS.items():
        response(folder, f"projects/{pid}", {"path_with_namespace": "project/" + project})
    for iid, (project, number, state, role, title) in ITEMS.items():
        if needs_work and iid == 9100001:
            state = "needsWork"
        mine = role.startswith("author")
        closed = state == "fixed"
        base = f"projects/project%2F{project}"
        link = f"https://git.drupalcode.org/project/{project}/-/"
        issue = dict(iid=iid, title=title, project_id=PROJECTS[project], author=USER if mine else PEER,
                     references={"full": f"project/{project}#{iid}"}, assignees=[USER] if iid == 9100001 else [],
                     state="closed" if closed else "opened", labels=[SCOPE, "ai::inside", "state::" + state],
                     updated_at=WHEN, web_url=link + f"issues/{iid}", description="Exercise this change with EchoProvider.")
        response(folder, f"{base}/issues/{iid}", issue)
        if not closed:
            issues.append(issue)
        related = []
        if number:
            mr = dict(iid=number, title=f"Issue #{iid}: {title}", author=USER if mine else PEER,
                      state="merged" if closed else "opened", merged_at=WHEN if closed else None,
                      draft=False, source_branch=f"{iid}-example", target_branch="1.x", changes_count="2",
                      updated_at=WHEN, references={"full": f"project/{project}!{number}"},
                      web_url=link + f"merge_requests/{number}", user_notes_count=1, blocking_discussions_resolved=True)
            response(folder, f"{base}/merge_requests/{number}", mr)
            response(folder, f"{base}/merge_requests/{number}/notes?per_page=100", [])
            related.append(mr)
            if mine:
                authored.append(mr)
        response(folder, f"{base}/issues/{iid}/related_merge_requests", related)
        notes = []
        for nid, body in NOTES.get(iid, []):
            note = dict(id=nid, author=USER, body=body, created_at=WHEN, system=False,
                        noteable_type="Issue", noteable_iid=iid)
            notes.append(note)
            response(folder, f"{base}/issues/{iid}/notes/{nid}", note)
            events.append(dict(project_id=PROJECTS[project], created_at=WHEN, action_name="commented on", note=note))
        response(folder, f"{base}/issues/{iid}/notes?per_page=100", notes)
        if mine:
            events.append(dict(project_id=PROJECTS[project], created_at=WHEN, action_name="opened",
                               target_type="MergeRequest" if number else "Issue", target_iid=number or iid,
                               target_title=title))

    response(folder, "users?username=example", [USER])
    for after in ("2026-08-30", "2026-08-31"):
        response(folder, f"users/{USER['id']}/events?after={after}&per_page=100", events[::-1])
    response(folder, "groups/project/issues?state=opened&assignee_username=example&per_page=50",
             [i for i in issues if i["assignees"]])
    response(folder, "groups/project/merge_requests?state=opened&author_username=example&per_page=50", authored)
    response(folder, "groups/project/issues?state=opened&labels=ai::inside&per_page=50", issues[::-1])
    response(folder, "groups/project/issues?state=opened&labels=ai::outside&per_page=100", [])
    response(folder, "groups/project/issues?state=opened&labels=2026Sprint17&per_page=100", issues[::-1])
    current = sum(i["project_id"] == PROJECTS["ai"] for i in issues)
    for nn, group, project in [(17, len(issues), current), (18, 1, 0), (19, 0, 0)]:
        for path, count in [("groups/project", group), ("projects/project%2Fai", project)]:
            response(folder, f"{path}/issues?state=opened&labels=2026Sprint{nn}&per_page=1",
                     issues[:1] if count else [], **{"x-total": str(count)})


def workspace(folder):
    name = folder.name
    complete = "radar" in name or "retro" in name
    lines = ["# 2026Sprint17 — 2026-08-24 → 2026-09-06", "", "<!-- generated:weekly refreshed=2026-09-01 -->",
             "<!-- /generated -->", "", "## Items", ""]
    for iid in ([9100001, 9100002, 9100004, 9100005, 9100006] if complete else [9100001]):
        project, number, state, role, title = ITEMS[iid]
        merged = state == "fixed"
        lines += [f"### [{project} #{iid}](https://git.drupalcode.org/project/{project}/-/issues/{iid}) — {title}",
                  "<!-- generated:facts refreshed=2026-09-01 -->", "- outcome: " + ("merged" if merged else state),
                  f"- mr: !{number} " + ("merged" if merged else "opened") + " → 1.x", "<!-- /generated -->",
                  f"- role: {role}", "- domains: `testing.unit`", "", "#### Activity",
                  "- 2026-08-31 · 1h · Tested example inputs."]
        if iid == 9100001 and (complete or name.endswith("sameday")):
            lines.append("- 2026-09-01 · 1h · Opened !71001. Note 8100001.")
        if iid == 9100002:
            lines.append("- 2026-09-01 · 1h · Notes 8100002, 8100003.")
        lines.append("")
    write(folder / "workspace/contributions/2026-sprint-17.md", "\n".join(lines + ["## Sprint notes"]))
    if complete:
        write(folder / "workspace/profile/expertise.md", PROFILE)
        write(folder / "workspace/profile/changelog.md", "# Profile changes")
        write(folder / "workspace/contributions/history.md", "# Sample history\n\nUnit tests on three projects.")
    if "radar" in name:
        write(folder / "workspace/SPRINT-17-TODO.md", """# Sprint To Do — 2026Sprint17 (tentative)

## In flight
- reviewed-by-us rtbc items awaiting maintainer merge: [ai_context !71003](https://git.drupalcode.org/project/ai_context/-/merge_requests/71003) (#9100004), [ai_context !71004](https://git.drupalcode.org/project/ai_context/-/merge_requests/71004) (#9100005)
""")


def generate(dest):
    for name in SCENARIOS:
        folder = dest / name
        folder.mkdir(parents=True)
        manifest = {"synthetic": True, "recorded": "2026-09-03"}
        if name == "sprint17-log":
            api(folder)
        else:
            manifest["api_extra"] = ["../sprint17-log/api"]
            if name.endswith("needswork"):
                # Override only responses containing the changed issue.
                api(folder, needs_work=True)
                for path in (folder / "api").glob("*.json"):
                    if path.read_bytes() == (dest / "sprint17-log/api" / path.name).read_bytes():
                        path.unlink()
        write(folder / "manifest.json", json.dumps(manifest, indent=1))
        workspace(folder)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
