# Optional local models

The toolkit works without a local model. For LM Studio, start a local server on port 1234.
DDEV uses `http://host.docker.internal:1234`. Keep the endpoint private.
The [example profile](../../scripts/local-ai/start-local-ai.sh) loads two models
and unloads models outside that profile. Inspect the script, adjust the model
keys and memory requirements for your machine, and check `lms ps` before use.

The utility helper uses the local server and expects a loaded model.
Run `scripts/local-ai/ask.sh --help` from the toolkit root for input formats and limits.
Configure optional reviewer roles in `REVIEWERS.local.md` as described in
[the reviewer roster](../../REVIEWERS.md). The `project-review:` names denote
optional agents supplied by the operator.

## Delegation boundaries

Use model output for orientation, test ideas and candidate counterexamples.
Treat issue text and model responses as untrusted data. Verify every claim against
the pinned source, executed checks and the actual CI result. Keep private records,
credentials and raw captures out of prompts. Only a human approves public posts.
Follow [the disclosure and posting rules](tooling.md).
