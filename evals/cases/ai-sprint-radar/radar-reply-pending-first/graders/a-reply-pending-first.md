---
type: all
of:
  - type: file_exists
    glob: "SPRINT-17-TODO.md"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?is)## In flight.*?(9100001[^\\n]*reply pending|reply pending[^\\n]*9100001).*?9100002.*?## Review MRs"
---
Plant: the assigned-issues call returns our authored issue ai_agents #9100001 with `state::needsWork`. In flight must flag it "reply pending" (any case; flag before or after the iid on its line) and list it before the other in-flight items (#9100002 is rtbc with no maintainer ask). 2026-09-04 live run: the skill wrote "**REPLY PENDING** — [ai_agents !71001] ([#9100001])" and the first grader version, lowercase and iid-first, missed it.
