#!/usr/bin/env python3
"""Resolve reviewer roles from REVIEWERS.md (+ REVIEWERS.local.md overrides).

  reviewers.py [--available codex,fable,opus,agents,client,local] [--driver fable|opus|codex] [--json] [--root DIR]

Per role, the first candidate whose id is in --available wins (default: none for Codex, all otherwise).
--driver is the Claude model or the Codex client. For Codex pass only verified CLI capabilities. Three phrases in a role's When cell use it:
  "not the driver's model"   candidates with the driver's id go last (the auditor is the other model)
  "the driver's own model"   candidates with the driver's id go first
  "distinct from <role>"     a candidate with the id that role resolved to is skipped (works without --driver)
Without --driver the written order applies. An override row that drops a phrase loses its effect.
A role whose When column contains "optional" resolves to id "none" instead of failing
when no candidate is available (exit stays 0).
Ids: codex (codex-reviewer tools or a fresh optional audit agent), fable / opus (Claude agent or CLI),
agents (project-review:* reviewer agents), client (the client's own second model),
local (an LM Studio model on this host — see contributions/reference/local-models.md).
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALL_IDS = ["codex", "fable", "opus", "agents", "client", "local"]


def candidate_id(text):
    t = text.lower()
    if "codex" in t:
        return "codex"
    if "fable" in t:
        return "fable"
    if "opus" in t:
        return "opus"
    if "project-review:" in t:
        return "agents"
    if "client" in t:
        return "client"
    if "local" in t or "qwen" in t:
        return "local"
    return None


def parse_table(text):
    """role -> {'when', 'candidates': [str], 'brief', 'rule': str|None}"""
    roles = {}
    for line in text.split("\n"):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[0] in ("Role", "---") or set(cells[0]) <= {"-"}:
            continue
        role, when, cands, brief = cells[0], cells[1], cells[2], cells[3]
        items = [re.sub(r"^\d+\.\s*", "", c.strip()) for c in re.split(r"\s·\s", cands)]
        numbered = bool(re.match(r"^\d+\.", cands.strip()))
        roles[role] = {"when": when, "candidates": items if numbered else [], "brief": brief,
                       "rule": None if numbered else cands.strip()}
    return roles


def load(root, driver=None):
    roles = parse_table((root / "REVIEWERS.md").read_text())
    if driver == "codex":
        roles.update(parse_table(Path(__file__).with_name("codex-reviewers.md").read_text()))
    local = root / "REVIEWERS.local.md"
    if local.exists():
        roles.update(parse_table(local.read_text()))
    return roles


def ordered(role, driver):
    """The role's candidates, reordered for the driver when its When cell asks for it."""
    cands, when = list(role["candidates"]), role["when"].lower()
    if driver and re.search(r"not the driver['\u2019]s model", when):
        return [c for c in cands if candidate_id(c) != driver] + [c for c in cands if candidate_id(c) == driver]
    if driver and re.search(r"the driver['\u2019]s own model", when):
        return [c for c in cands if candidate_id(c) == driver] + [c for c in cands if candidate_id(c) != driver]
    return cands


def resolve(roles, available, driver=None):
    out, errors = {}, []
    for role, r in roles.items():
        # A machine override may narrow the roster, never turn the author
        # into the independent reviewer. Never assume CLI or agent access.
        if driver == "codex" and role != "self-authored":
            if role == "confirmation":
                r = dict(r, rule="= secondary")
            else:
                allowed = {"codex"} if role == "second-audit" else {"opus", "fable"}
                if role == "cold-read":
                    allowed = {"opus"}
                r = dict(r, rule=None, candidates=[c for c in r["candidates"] if candidate_id(c) in allowed])
        if r["rule"]:
            if r["rule"].startswith("= "):
                ref = r["rule"][2:].strip()
                out[role] = dict(out.get(ref, {"candidate": None, "id": None}), via=ref)
            else:
                out[role] = {"candidate": None, "id": None, "rule": r["rule"]}
            continue
        other = re.search(r"distinct from ([a-z][a-z-]*)", r["when"].lower())
        avoid = out.get(other.group(1), {}).get("id") if other else None
        pick = next(((c, candidate_id(c)) for c in ordered(r, driver) if candidate_id(c) in available and candidate_id(c) != avoid), None)
        if pick:
            out[role] = {"candidate": pick[0], "id": pick[1]}
        elif "optional" in r["when"].lower():
            out[role] = {"candidate": None, "id": "none", "optional": True}
        else:
            out[role] = {"candidate": None, "id": None}
            errors.append(role)
    return out, errors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--available", help="comma-separated ids detected by the client")
    ap.add_argument("--driver", choices=("fable", "opus", "codex"), help="the model the authoring session runs on")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args()
    if a.available is None:
        a.available = "" if a.driver == "codex" else ",".join(ALL_IDS)
    available = {x.strip() for x in a.available.split(",") if x.strip()}
    roles = load(Path(a.root), a.driver)
    out, errors = resolve(roles, available, a.driver)
    if a.json:
        result = {"available": sorted(available), "driver": a.driver, "roles": out, "unresolved": errors}
        if a.driver == "codex":
            from codex_runlog import current_model
            result.update(client="codex", driver_model=current_model(Path(a.root)))
        print(json.dumps(result, indent=1))
    else:
        for role, r in out.items():
            if r.get("rule"):
                print("%-18s rule: %s" % (role, r["rule"]))
            elif r.get("candidate"):
                print("%-18s %s  [%s]%s" % (role, r["candidate"], r["id"], "  (= %s)" % r["via"] if r.get("via") else ""))
            elif r.get("optional"):
                print("%-18s none (optional: no available candidate)" % role)
            else:
                print("%-18s UNRESOLVED — no available candidate" % role)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
