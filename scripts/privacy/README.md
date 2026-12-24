# Local privacy and secret checks

Run from the outer project root before sharing a snapshot or moving records. Requirements are Python 3.11+, Git and [Gitleaks](https://github.com/gitleaks/gitleaks) v8 on PATH, tested with 8.30.1. On macOS, `brew install gitleaks` is one installation option. All scanning happens locally. Only `--check-origin` requests remote refs. Run in a complete, non-shallow checkout.

## Run the checks

For the first audit, create a private directory outside the checkout. Set `private` to that directory on subsequent runs. Edit the terms file to include aliases, names, usernames, organization or client names, internal hosts, private repository URLs and recognizable project identifiers. Use one literal per line. Blank lines, terms shorter than three bytes and lines starting with `#` are ignored. ASCII matching is case insensitive. The scanner also uses the local Git name and email and the home directory basename. Keep this file and the reports out of source control.

```bash
umask 077
private="$HOME/.local/share/drupal-ai-audit"
mkdir -p "$private"
touch "$private/terms.txt"
```

Run the complete check. The scanner verifies the refs advertised by origin against objects reachable from local refs. If any are missing, refresh the branch, tag or pull request refs in a private checkout before retrying. It never changes refs.

```bash
python3 scripts/privacy/audit.py --check-origin --include-local \
  --terms "$private/terms.txt" --report "$private/full-$(date +%Y%m%d-%H%M%S).json"
```

Check the index before committing. This scans **whole changed files** from the index, even if the working copies differ. A flag can belong to an older line. No hooks are installed.

```bash
python3 scripts/privacy/audit.py --scope staged --terms "$private/terms.txt" \
  --report "$private/staged-$(date +%Y%m%d-%H%M%S).json"
```

The audit stays inside the toolkit and never follows the pointer to a separate private repository. The ignored local scope includes the default `.contrib-data/` workspace and `.contrib-data-dir`.

Use `--scope worktree` for a current snapshot, `--scope history` for Git history or the default `all` for history, current files and the staged changes. Use `--include-local` only with worktree or all. Run `python3 scripts/privacy/test_audit.py` to exercise the installed scanner with disposable fixtures.

## Interpret a result

- **0** means the selected inputs produced no flags. Check the counts. An empty index scan says nothing about the rest of the project.
- **1** means review is required. This is expected for a private repository with real ledgers, author metadata or historical credentials. A finding can appear in multiple scopes. Counts are not unique credentials or people.
- **2** means incomplete. Check tool versions, network access for the optional remote check, checkout completeness, unresolved merges, archive limits, paths and output permissions. Do not treat errors as clean results.

The terminal summary contains counts only. The optional JSON report is created once, owner-only, outside the checkout. Each finding has a scope, category, rule, file or object location, and a one-based line when available. A zero line refers to a path or whole file. Treat filenames as private. Reports omit matched values, line excerpts, commit subjects and author fields. Inspect a private report locally, e.g. with:

```bash
jq -r '.findings[] | select(.category=="gitleaks" or .category=="sensitive") |
  [.scope,.rule,.path,.line] | @tsv' "$report"
```

Set `report` to the saved JSON path before running that command. Never paste raw diagnostics or full evidence into public issues.

1. Triage `gitleaks` and `sensitive` first. Verify context locally. Revoke active exposed credentials, review use, remove the capture source and record disposition privately. Retired keys still count. Avoid broad exceptions for evidence or fixtures.
2. Check `privacy` hits such as names, home paths, email, user records, phones, private IPs and document authors. Some are examples, version strings, or required attribution. Add missing identities to your private terms and rerun.
3. Review `boundary` for personal records and sensitive filenames. Keep real records and private research out of any public export, even without a pattern match. Inspect `manual` files, including image pixels, document content and metadata, before release.
4. Run again on the exact proposed public checkout. Review all remaining flags. A private history report cannot certify a public artifact.

## Coverage and limits

- Gitleaks checks patches across all local refs including root and merge diffs. A second pass checks every available blob, commit, tag and tree entry name, including local objects unreachable from refs. Objects are scanned once per ID with a representative path when available. The report distinguishes local unreachable objects from shared history. The generic checks record the first match per rule per input. Built-in Gitleaks rules are used without repository ignore files or inline suppression comments.
- Current files include tracked and non-ignored untracked files. Symlink targets are read as text. The optional local sweep adds ignored records under contributions, eval results, contribution cache, golden-set results, research and presentations, skipping Python bytecode caches and symlinks. It excludes machine secrets such as the DDEV environment file. Independent Composer clones, external services, GitHub logs and attachments, reflog messages, backups and other ignored files are outside scope.
- ZIP and Office members are read up to two archive levels, with a 64 MiB expanded size limit per container. Encrypted or unreadable archives can stop the scan. No OCR or PDF text extraction is performed. Flagged binaries require manual inspection. Pattern checks cannot identify every person, token type or sensitive narrative.
- For the second Gitleaks pass the tool temporarily writes permission-restricted copies under the system temporary directory. Use a trusted local temp volume outside the checkout. Normal cleanup removes the directory. After a forced termination, check for leftover `privacy-audit-*` directories. Avoid concurrent edits or Git maintenance while scanning.
