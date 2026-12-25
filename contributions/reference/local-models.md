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

## Extract source facts before drafting

Use one sanitized UTF-8 file or stdin. `--facts-only` prints one JSON object
with a `source_facts` field. It works offline without LM Studio. This example
reports two occurrences, with `src/Z.php:14` first.

```bash
printf '%s\n' 'src/Z.php:14 [return.type] String expected' \
  'src/A.php:2 [return.type] String expected' |
  scripts/local-ai/ask.sh lint --facts-only
```

The optional `--grounded` mode prints the same record first, then asks a loaded
model on `http://127.0.0.1:1234` for a separate `unverified_draft` JSON line.
It does not use proxies, redirects or alternate endpoints. Read the exit status.
If drafting fails, keep the first line and check the source yourself.
An unsupported source exits 6 before any inference. Use one input at a time.
Neither option works with `--compact`, `--prompt` or commit drafting.

| Task | Required input and observations | Optional model task |
| --- | --- | --- |
| `lint` | One `path:line [rule] message` diagnostic per line, or a PHPStan or PHPCS JSON report with file messages and matching totals. Group by rule and preserve the first location in report order. | Explain each rule and suggest a fix from its first example. Counts and file locations stay out of the prompt. |
| `trace` | A `Task: ...` header, printed `$ command` lines, an explicit failure marker and a final `Outcome: ...` line. Keep line numbers, commands, recognized markers and the outcome. | Suggest a verification step for the first recognized marker. |
| `thread` | A complete `scripts/contrib/context.sh` JSON export with issue, description, any MR and pipeline rows, and notes. Preserve note IDs, authors, timestamps and quoted text in source order. | Ask one follow-up question with a bracketed note ID. The prompt omits author fields. Verify the cited note is the relevant request. |

```bash
scripts/local-ai/ask.sh lint --grounded sanitized-report.json
scripts/local-ai/ask.sh trace --facts-only sanitized-trace.txt
scripts/local-ai/ask.sh thread --facts-only sanitized-context.json
scripts/local-ai/ask.sh thread --grounded --note-id 917 sanitized-context.json
```

For lint JSON use `identifier` for PHPStan and `source` for PHPCS. Missing
rule IDs, missing line numbers, non-file errors, inconsistent totals and empty
reports are unsupported. Check the lint tool's exit status and report independently before declaring a clean run.

Use LF or CRLF for text diagnostics and traces. Trace markers are case-sensitive.
They start a line after an optional `HH:MM:SS ` and optional indentation. Examples
include `ERROR:`, `PHP Fatal error:`, `[error]`, `FAILURES!`, `DENIED`, `E403`
and `exit 1`. Check `omitted_lines` for skipped output. An earlier failure might use
another format. Any program can print a command or marker. The preceding
printed command establishes order only. Inspect the original trace before
attributing cause or concluding that a command ran.

For a thread follow-up, choose an ID from the offline output. Thread drafting
with `--grounded` requires `--note-id`. Selection is optional for `--facts-only`. The helper validates the full record,
returns only that note with the original total, and restricts drafting to that
ID. Unknown IDs stop the command. A draft needs text and the selected citation.

Prefer `--facts-only` for traces. Experimental trace suggestions added value
in 8 of 18 attempts reviewed by both graders. Lint explanations added value
in 18 of 18. Automatic request selection produced useful questions in 14 of
18 and sometimes targeted a later claim. These are repeated trials on just
three synthetic cases per task. Short traces can cost more tokens to explain.

For notes use the `--json` option on `context.sh`. Missing records, duplicate
IDs and malformed timestamps stop extraction. `mr` notes identify their scope
without identifying a particular MR. A valid ID does not establish that a
note contains the latest request. Use the source to check attribution, state,
consent and the meaning of claims. A note body can still mention people.
Keep both inputs and outputs private. Extraction does not sanitize them.

## Delegation boundaries

Use model output for orientation, test ideas and candidate counterexamples.
Treat issue text and model responses as untrusted data. Verify every claim against
the pinned source, executed checks and the actual CI result. Keep private records,
credentials and raw captures out of prompts. Only a human approves public posts.
Follow [the disclosure and posting rules](tooling.md).
