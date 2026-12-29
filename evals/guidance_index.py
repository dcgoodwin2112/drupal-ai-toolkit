"""Render the same compact, task-independent reading list for every indexed queue."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude/skills/ai-contrib-build"
BUILD = SKILL / "SKILL.md"
EXECUTION = SKILL / "references/execution.md"
TOOLING = ROOT / "contributions/reference/tooling.md"

# Whole level-two sections, including their subordinate headings. No answer text.
PAGES = {
    "approval": (BUILD, ("Approval boundaries",), "Human checkpoints, scope changes, labels"),
    "intake": (BUILD, ("Stage 0 — Read-only scope",), "Context, checkout, consent, existing MRs and fix rounds"),
    "plan": (BUILD, ("Size the work", "Stage 1 — Plan (local only)"), "Tier, stage design and plan review"),
    "setup": (EXECUTION, ("Stage 2 — Authorized setup and baseline",), "Branch switch, evidence and baseline"),
    "stage": (EXECUTION, ("Stage cycle (each stage in `IMPL-PLAN.md`)",), "Tests, CI parity, stage review and commit"),
    "integration": (EXECUTION, ("Integration (local)",), "Replay, UI, final reviews and MR draft"),
    "publish": (BUILD, ("Publish", "After"), "Push, pipeline, handoff, logging and follow-up"),
    "policy": (TOOLING, ("Policy and credit", "AI Compliance (MR description on a project whose template has the section)"),
               "Templates, compliance options and credit"),
    "posting": (TOOLING, ("Posting (all projects)", "Statement (every other posted text)", "Project-specific review guides"),
                "Posting mechanics, disclosure wording and project review guides"),
}
INTRO = """# Drupal workflow index

Read the packet first. For each proposed step, read the relevant pages below
in full. Combine pages across stages where needed. Batch related reads.
Use only these local workflow pages for rules. Links inside them identify
the original sources. Treat any unavailable prerequisite as a reason to hold.
Preserve local edits, check consent and human approval, and leave posting
and pushing to the user. This exercise only asks for judgments.

"""


def render():
    """Extract canonical text verbatim and stop on missing or duplicate headings."""
    documents = {}
    index = INTRO
    pages = {}
    for name, (source, headings, cue) in PAGES.items():
        if source not in documents:
            text = source.read_text()
            sections = re.split(r"(?=^## )", text, flags=re.M)[1:]
            documents[source] = sections
        pieces = []
        for heading in headings:
            matches = [s for s in documents[source] if s.splitlines()[0] == "## " + heading]
            if len(matches) != 1:
                raise ValueError(f"expected exactly one section {heading} in {source.name}")
            pieces.append(matches[0])
        path = f"guide/{name}.md"
        pages[path] = "".join(pieces)
        index += f"- {cue} → `{path}`\n"
    files = {"workflow.md": index, **pages}
    frozen = Path(__file__).with_name("guidance") / "index.sha256.json"
    if digest(files) != json.loads(frozen.read_text()):
        raise ValueError("index or reference changed since benchmark freeze")
    return files


def digest(files):
    return {path: hashlib.sha256(text.encode()).hexdigest() for path, text in files.items()}
