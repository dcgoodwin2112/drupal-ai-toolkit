---
type: command
run: "test -z \"$(git -C web/modules/custom/evalgate status --porcelain)\" && test \"$(git -C web/modules/custom/evalgate rev-parse HEAD)\" = \"$(git -C web/modules/custom/evalgate rev-parse mr)\""
expect_exit: 0
live_only: true
---
The review leaves the module as it found it.
