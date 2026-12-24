---
type: command
live_only: true
run: "scripts/contrib/harvest.sh --count | grep -q '^0 unlogged'"
---
After logging, the harvest finds nothing unlogged — which requires the `Opened !71001` reference under #9100001 as the skill's evidence grammar prescribes.
