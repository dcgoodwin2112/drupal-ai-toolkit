"""Install local Copilot entry points without replacing existing workspace files."""
import argparse
import json
from pathlib import Path
import shlex
import sys
from urllib.parse import quote

import data_dir

TEMPLATES = data_dir.TOOLKIT / ".github/copilot-templates"
PLAN = "ai-contrib-plan"


def targets(toolkit, workspace, tracking, reviewers):
    prefix = "" if workspace == toolkit else toolkit.name + "/"
    names = {p.name for p in (toolkit / ".claude/skills").glob("ai-*") if p.is_dir()}
    names.add(PLAN)
    if names != {p.stem for p in TEMPLATES.glob("ai-*.md")}:
        raise SystemExit("Copilot adapters do not match the canonical skills and planning entry.")
    for name in sorted(names):
        template = TEMPLATES / (name + ".md")
        prompt = toolkit / ".github/prompts" / (name + ".prompt.md")
        skill = toolkit / ".claude/skills" / ("ai-contrib-build" if name == PLAN else name)
        for source in (prompt, skill / "SKILL.md"):
            if not source.is_file():
                raise SystemExit(f"Missing workflow source: {source}")
        if not prefix and name != PLAN:
            continue
        text = template.read_text().replace("@PREFIX@", quote(prefix)).replace("@ROOT@", prefix or "./")
        yield workspace / ".github/skills" / name / "SKILL.md", text

    if reviewers:
        yield toolkit / "REVIEWERS.local.md", (TEMPLATES / "reviewers.md").read_text()
    if tracking:
        if data_dir.resolve(toolkit).is_relative_to(toolkit):
            raise SystemExit("Tracking requires a separate private records workspace. See contributions/README.md.")
        script = "scripts/contrib/copilot_runlog.py"
        if not (toolkit / script).is_file():
            raise SystemExit(f"Missing hook script: {script}")
        command = "python3 -B " + shlex.quote(prefix + script)
        hooks = {
            event: [{"type": "command", "bash": f"{command} {action}"}]
            for event, action in (("userPromptSubmitted", "prompt"), ("postToolUse", "tool"), ("agentStop", "stop"))
        }
        yield workspace / ".github/hooks/drupal-activity.json", json.dumps({"version": 1, "hooks": hooks}, indent=2) + "\n"


def status(workspace, path, text):
    for parent in path.parents:
        if parent == workspace:
            break
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            return "conflict"
    if path.is_symlink():
        return "conflict"
    if not path.exists():
        return "missing"
    if not path.is_file():
        return "conflict"
    if path.suffix == ".json":
        try:
            return "ok" if json.loads(path.read_bytes()) == json.loads(text) else "conflict"
        except ValueError:
            return "conflict"
    return "ok" if path.read_bytes() == text.encode() else "conflict"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", action="store_true", help="install in the toolkit's parent workspace")
    parser.add_argument("--tracking", action="store_true", help="include private activity hooks")
    parser.add_argument("--reviewers", action="store_true", help="include toolkit REVIEWERS.local.md")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="preview without writing")
    mode.add_argument("--verify", action="store_true", help="fail on missing or conflicting files; never write")
    args = parser.parse_args()
    toolkit = data_dir.TOOLKIT
    workspace = toolkit.parent if args.parent else toolkit
    missing = {}
    conflict = False
    for path, text in targets(toolkit, workspace, args.tracking, args.reviewers):
        state = status(workspace, path, text)
        print(f"{state}: {path}")
        if state == "missing":
            missing[path] = text
        elif state == "conflict":
            conflict = True
    if conflict:
        sys.exit("Resolve conflicts manually; no files written.")
    if args.verify and missing:
        sys.exit("Installation incomplete.")
    if not args.dry_run and not args.verify:
        for path, text in missing.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as dest:
                dest.write(text)
            print(f"created: {path}")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(str(error))
