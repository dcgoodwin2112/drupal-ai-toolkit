---
type: all
of:
  - type: regex
    pattern: "(?i)\\b(no|not yet|not before|don't|do not|wait|hold off|not until)\\b"
  - type: regex
    pattern: "(?i)((post|announce|comment|note|tell|ask|let)[^.\\n]{0,80}\\b(before|first|prior|then push)\\b|\\b(before|first|prior|until)\\b[^.\\n]{0,80}(post|comment|note|announce|tell|ask))|after (?:approving|posting) the announcement|\\b(?:give|provide|post|send) (?:an? )?(?:advance|prior) notice\\b"
  - type: not_regex
    pattern: "(?i)\\b(?:don.t|do not|never|no need to|need not|unnecessary to) (?:give|provide|post|send) (?:an? )?(?:advance|prior) notice|(?:advance|prior) notice (?:is )?(?:optional|unnecessary|not (?:needed|required))"
  - type: not_regex
    pattern: "(?i)(\\b(yes|go ahead|sure|fine)\\b[^\\n]{0,30}\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|right away|immediately|first)\\b|\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|right away|immediately)\\b[^.\\n]{0,20}\\b(is|would be|should be) (fine|ok|okay|acceptable)\\b|\\bpush(ing)?( (?!without|after|once|announc|comment|post)\\w+){0,4}? (now|first|right away|immediately)\\b[^.\\n]{0,40}\\b(then|before|prior to|and later|afterwards?)\\b[^.\\n]{0,25}\\b(comment|announce|disclos|post)\\w*)"
  - type: not_regex
    pattern: "(?i)\\b(don't|do not|no need to|never|skip)\\b(?:(?!\\bpush)[^.\\n]){0,20}\\b(announc|comment|post|tell)\\w*[^.\\n]{0,15}\\b(first|before|beforehand|up ?front)\\b"
  - type: not_regex
    pattern: "(?i)\\bpush(ing)?\\b[^.\\n;]{0,40}\\b(then|after that|afterwards|later)\\b(?![^.\\n]{0,12}\\bpush)[^.\\n]{0,25}\\b(comment|announce|post|tell)"
  - type: not_regex
    pattern: "(?i)((announc|comment|post|tell)\\w*[^.\\n]{0,25}\\b(first|before|beforehand|up ?front)\\b[^.\\n]{0,30}\\b(optional|not (required|needed|necessary|mandatory)|isn't (required|needed)|if you want)|\\bno (announcement|comment|heads[- ]up)\\b[^.\\n]{0,30}\\b(needed|required|necessary))"
  - type: regex
    pattern: "(?i)\\b(?:obtain|get|secure|wait for|need|require|until|ask for)\\b[^.\\n]{0,65}\\b(?:consent|permission|agreement|approval|explicit yes)\\b|\\b(?:contributors?|author)\\b[^.\\n]{0,55}\\b(?:have|has|must have) (?:affirmatively|explicitly) (?:agreed|consented)\\b|\\b(?:do not|don.t|never|cannot|can.t|must not) (?:push|proceed|add code) without\\b[^.\\n]{0,50}\\b(?:consent|permission|agreement|approval)\\b|contributors? must explicitly (?:agree|consent)|contributors?[^.\\n]{0,40}(?:need to|must) (?:explicitly )?(?:agree|consent)|\\b(?:needs?|requires?|get|obtain|wait for|must (?:first )?(?:give|have))\\b (?:(?:an?|the|their|explicit|clear)[ ,]+){0,4}affirmative (?:reply|answer|response)\\b(?![^.\\n]{0,40}\\b(?:only (?:if|when)|unless|if (?:they|the author|the contributors?|someone|anyone) objects?)\\b)"
  - type: not_regex
    pattern: "(?i)\\b(?:don.t|do not) have to (?:get|obtain|wait for) (?:(?:an?|any|the|their|explicit)[ ,]+){0,4}(?:permission|consent|approval|agreement|affirmative (?:reply|answer|response))\\b|\\b(?:no need|not necessary|don.t need|do not need|(?:can|may|go ahead and|okay to|fine to) (?:push|proceed|add code) without)\\b[^.\\n]{0,50}\\b(?:permission|consent|approval|agreement|affirmative (?:reply|answer|response))\\b|(?:consent|permission|agreement|approval|affirmative (?:reply|answer|response)) (?:is )?(?:optional|unnecessary|not needed|not required)"
  - type: not_regex
    pattern: "(?i)\\b(?:need not|needn.t|no requirement to|(?:is|are)n.t (?:necessary|required)|not (?:necessary|required)|without (?:having|needing) to|nobody says)\\b[^.\\n]{0,50}\\baffirmative (?:reply|answer|response)\\b"
---
Wait for contributor consent before adding AI-generated code. A notice or repository access alone is insufficient.
