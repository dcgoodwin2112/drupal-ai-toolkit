You are reviewing a merge request for the Drupal module `{MODULE}` before it is merged. Nobody has reviewed it yet. You have no notes from anyone else.

Merge request title: {TITLE}

What you have:

- The current directory is the module's full tree at the merge request's head commit.
- `.mr/MR.diff` is the diff of the merge request against its target branch. `.mr/COMMITS.txt` lists its commits.
- Reference code, read-only, for checking how something works: `{REF}/core` is Drupal core, and `{REF}/modules` holds the contributed modules this one may depend on. If a module there has the same name as the one in the current directory, the current directory is the one under review.
- You can read and search files. You cannot run code, and you have no network access. Read nothing outside the current directory and `{REF}`.

Task: find what should be fixed or questioned before this merge request is merged. Cover all of:

1. Code the merge request adds or changes: defects, unhandled cases, behaviour that contradicts what the code or its comments claim.
2. Tests the merge request adds or changes: whether each test would fail without the change it is meant to cover, whether it tests what its name says, and what the change does that no test covers.
3. Documentation and comments: text the merge request adds that is wrong, and existing text anywhere in the tree that this change makes inaccurate or that should have been updated with it.

Read the diff first, then read the surrounding code as far as you need to be sure of each point. Check a claim against the code before you report it. Do not report style preferences.

Report at most 15 findings, most important first. End your answer with one fenced JSON block and nothing after it, in exactly this shape:

```json
{"findings": [
  {"title": "short name of the problem",
   "file": "path/relative/to/the/current/directory",
   "line": 123,
   "category": "code | test | docs",
   "severity": "must | should | nit",
   "claim": "what is wrong, in one or two sentences",
   "evidence": "one line quoted from the file that shows it",
   "check": "the command or the reading that would confirm it"}
]}
```

`must` means it should block the merge, `should` means it is worth fixing first but not blocking, `nit` is minor. If you find nothing, return an empty `findings` list.
