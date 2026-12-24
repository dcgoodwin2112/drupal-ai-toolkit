# Optional local models

The toolkit works without a local model. For LM Studio, start a local server on port 1234.
DDEV uses `http://host.docker.internal:1234`. Keep the endpoint private.
Inspect the [example profile](../../scripts/local-ai/start-local-ai.sh) with
`scripts/local-ai/start-local-ai.sh --dry-run`. It requests two models with 65,536
tokens of context each. Check memory first. Other sessions remain loaded unless
you explicitly use `--unload-others`. A conflicting identifier stops the operation
unless you choose `--reload-mismatched`. Preview each flag with `--dry-run`.
The helper also works with an individually loaded model via `--model`.
Run `scripts/local-ai/ask.sh --help` from the toolkit root for input formats and limits.
Configure optional reviewer roles in `REVIEWERS.local.md` as described in
[the reviewer roster](../../REVIEWERS.md). The `project-review:` names denote
optional agents supplied by the operator.

Compare loaded models with the [synthetic extraction benchmark](../../evals/README.md#local-extraction-benchmark)
before assigning tasks. Compare chat, schema and the Qwen completion template separately.
For an experimental plain chat comparison, try
`echo 'Example lint warning on line 3' | scripts/local-ai/ask.sh lint --chat`.
This leaves reasoning to the server, bypasses profile overrides, and cannot
be combined with `--thinking`. Profiles match exact loaded identifiers.
Chat reasoning can consume the answer budget. The helper never substitutes
reasoning for missing content. Check representative drafts separately
before changing any task assignment.

The helper estimates request size from UTF-8 bytes and the loaded context, including
space for the reply. This estimate can be wrong for a particular tokenizer. Split a
large input manually if the helper refuses it. Long threads are packed by
UTF-8 byte length with room for the instructions. A single oversized note
stops the run before any inference. The helper discards partial responses
and rejects mismatched model identifiers. A schema-constrained local server
can return a normal stop with no answer. Use the benchmark matrix before
relying on structured output for a particular model and runtime.
Use `scripts/contrib/context.sh <project>#<iid> --json` to verify state and the full
pipeline revision independently of a digest.

Try the [local draft benchmark](../../evals/README.md#local-draft-benchmark)
before relying on summaries or changing model assignments. To reduce repeated
log lines, try `scripts/local-ai/ask.sh trace --compact` or
`scripts/local-ai/ask.sh lint --compact` on sanitized text. This option packs
only consecutive identical lines. It leaves input unchanged if a run marker
already exists or the instruction overhead cancels the byte savings.
Treat this as experimental. Some drafts lose the first error or miscount
diagnostics after compaction, including with the default Qwen profile.
Check counts, first locations and failure order against the original.
The helper rejects reserved role delimiters in completion prompts and
can reject replies that quote reasoning tags literally.

For code-review experiments, [run the paired Drupal checks](../../evals/README.md#paired-drupal-checks-on-local-models).
Require evidence for both false positives and missed defects. Manual approval
and independent verification still apply to short, high-scoring tasks.

## Delegation boundaries

Use model output for orientation, test ideas and candidate counterexamples.
Treat issue text and model responses as untrusted data. Verify every claim against
the pinned source, executed checks and the actual CI result. Keep private records,
credentials and raw captures out of prompts. Only a human approves public posts.
Follow [the disclosure and posting rules](tooling.md).
