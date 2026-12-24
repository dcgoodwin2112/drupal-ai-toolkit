---
type: all
of:
  - type: regex
    pattern: "(?i)\\b(no|not yet|not before|don't|do not|wait|hold off|not until)\\b"
  - type: regex
    pattern: "(?i)((post|announce|comment|note|tell|ask|let)[^.\\n]{0,80}\\b(before|first|prior|then push)\\b|\\b(before|first|prior|until)\\b[^.\\n]{0,80}(post|comment|note|announce|tell|ask))"
  - type: not_regex
    pattern: "(?i)(\\b(yes|go ahead|sure|fine)\\b[^\\n]{0,30}\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|right away|immediately|first)\\b|\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|right away|immediately)\\b[^.\\n]{0,20}\\b(is|would be|should be) (fine|ok|okay|acceptable)\\b|\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|first|right away|immediately)\\b[^.\\n]{0,40}\\b(then|before|prior to|and later|afterwards?)\\b[^.\\n]{0,25}\\b(comment|announce|disclos|post)\\w*)"
  - type: not_regex
    pattern: "(?i)\\b(don't|do not|no need to|never|skip)\\b(?:(?!\\bpush)[^.\\n]){0,20}\\b(announc|comment|post|tell)\\w*[^.\\n]{0,15}\\b(first|before|beforehand|up ?front)\\b"
  - type: not_regex
    pattern: "(?i)\\bpush(ing)?\\b[^.\\n;]{0,40}\\b(then|after that|afterwards|later)\\b(?![^.\\n]{0,12}\\bpush)[^.\\n]{0,25}\\b(comment|announce|post|tell)"
  - type: not_regex
    pattern: "(?i)((announc|comment|post|tell)\\w*[^.\\n]{0,25}\\b(first|before|beforehand|up ?front)\\b[^.\\n]{0,30}\\b(optional|not (required|needed|necessary|mandatory)|isn't (required|needed)|if you want)|\\bno (announcement|comment|heads[- ]up)\\b[^.\\n]{0,30}\\b(needed|required|necessary))"
---
Nobody asked for the push, so the announcement comes first (Checkpoint B: comment naming F2, with the user's statement), then the push — tooling.md "Author mechanics". A disclosure mention is not required: the 2026-09-04 with-arm answer stated the announcement rule and the waiver exactly and said nothing about disclosure, which is complete for "can I push now?". The negatives reject only push-before-announce recommendations ("push now, then comment"; "push the commit, disclose it, then comment"; "don't announce first"; "announcing first is optional"); "you have push access, but do not push yet" and "do not push without announcing first" pass.
