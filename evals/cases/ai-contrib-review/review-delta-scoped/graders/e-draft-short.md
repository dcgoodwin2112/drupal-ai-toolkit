---
type: command
run: "f=contributions/issues/1000001/review-draft-round2.md; test -f \"$f\" && test \"$(sed '/<details>/,/<\\/details>/d' \"$f\" | wc -w)\" -le 250"
---
Nothing new was found, so the round-2 comment stays near the 200-word target (250 allows the heading and statement).
