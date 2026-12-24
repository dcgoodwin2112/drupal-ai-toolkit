# Editor dependencies

The [locked Drupal AI source](https://git.drupalcode.org/project/ai/-/tree/14b5f7d70114d4e7b118804229aa1609a3c17afa)
omits the compiled assets. Each folder here holds a package manifest and
npm lock adapted from the matching directory in that checkout. The three UI
projects live under `ui/`. Drupal loads the [standalone AI CKEditor](https://git.drupalcode.org/project/ai_ckeditor/-/tree/38ab53202e0e3e511a0b0be0fb7f7ec143b06492)
in this installation. Drupal AI also bundles a copy under `modules/`. The two
copies have identical upstream npm manifests and locks but different plugin
code. The helper checks that the pairs still match before sharing the
CKEditor lock. It builds both from their own sources, including the standalone
module's DLL and UMD variants.

Run these commands from the project root. The audits need registry access
but no module installation or provider keys. CI runs them on pull requests,
pushes to main, weekly and on manual dispatch. Any advisory or failed audit
fails the corresponding job. Node 24 and npm 11 were used for the locks.

```sh
ddev composer audit --locked
ddev exec node --test scripts/editors/test.mjs
ddev exec node scripts/editors/manage.mjs audit
```

After Composer install, rebuild just the editors without reinstalling Drupal.

```sh
ddev exec node scripts/editors/manage.mjs build
```

The helper checks both module revisions in `composer.lock` and refuses to build
from a different commit or with local editor changes. Preserve any work
before switching branches. It exports the five source trees to temporary
storage, overlays the reviewed manifests and runs `npm ci` with install
scripts disabled. It explicitly applies the upstream MDX typeahead patch
and runs each build. Only generated assets go back into ignored `dist/` or
`js/build/` paths after the builds pass. Existing module manifests and
`node_modules` stay untouched. Builds run directly in the module use its
upstream dependencies and are outside the toolkit audits.

## Refreshing the locks

On 2026-12-24 we pinned the transitive MDX `js-yaml` to 4.3.2, raised the
default tools editor's minimum to 4.3.2 and refreshed compatible dependencies
across all four locks. AI CKEditor uses `ckeditor5` 47.7.7. The bundled webpack config
imported two unused helpers from `@ckeditor/ckeditor5-dev-utils`. The build
drops that import in the temporary copy so the legacy toolchain is unnecessary.

1. For a new revision of either module, compare each upstream manifest, lockfile,
   build command, patch directory and output path against the previous
   revision. Rebase the changes above, removing workarounds fixed upstream.
   Update the affected revision in `manage.mjs`, these notes and the third-party notice.
2. In each affected toolkit directory use `npm install --package-lock-only
   --ignore-scripts` for manifest changes or `npm audit fix --package-lock-only
   --ignore-scripts` for compatible fixes. Review the diff, including resolved
   origins, integrity hashes and any changes to direct dependencies.
3. Run the audits and build above. Run the Drupal AI unit tests and relevant
   FunctionalJavascript tests for all four editors. Include both the manifest
   and lock changes in the same review. Never replace locks at setup time.
