# Third-party notices

The toolkit uses the [GNU General Public License, version 2 or later](LICENSE.txt).
Upstream contributors retain their copyrights. This source distribution is
provided without warranty to the extent permitted by law.

## Drupal

- [Drupal recommended project](https://www.drupal.org/project/drupal) supplied
  the Composer template. The toolkit customizes its dependencies, source
  checkout preferences and local CI commands. Drupal core supplies the
  editor and Git settings and the scaffold files under `web/`. The local
  settings file builds on Drupal defaults with DDEV support, a project sync
  path and test extension discovery.
- [Drupal AI](https://git.drupalcode.org/project/ai/-/tree/14b5f7d70114d4e7b118804229aa1609a3c17afa)
  supplies the four editor package manifests and lockfiles in
  [scripts/editors](scripts/editors/README.md). On 2026-12-24 the toolkit
  updated the dependency locks and adapted the YAML and CKEditor dependencies.
  [Standalone AI CKEditor](https://git.drupalcode.org/project/ai_ckeditor/-/tree/38ab53202e0e3e511a0b0be0fb7f7ec143b06492)
  shares the same upstream npm files. The build removes one unused webpack
  import in a temporary copy of the bundled plugin.
- [AI Best Practices](https://www.drupal.org/project/ai_best_practices)
  supplies the generated guidance in `AGENTS.md` and the client integration.
  Composer generates the installed skill collection locally.
- Drupal [GitLab Templates](https://git.drupalcode.org/project/gitlab_templates/-/tree/d724def65d84348244894f64f4cbd800a7dcea75)
  supplies `scripts/ci/cspell/cspell.template.json` from `assets/.cspell.json`
  and the locally adapted `scripts/ci/cspell/prepare-cspell.php`. The PHP
  copy replaces the upstream shebang with source and change notes.

These Drupal project sources are distributed under the
[Drupal licensing terms](https://www.drupal.org/about/licensing).

## DDEV

[DDEV](https://github.com/ddev/ddev) supplies the local container configuration
template. The [Selenium Standalone Chrome add-on 2.2.1](https://github.com/ddev/ddev-selenium-standalone-chrome/tree/2.2.1)
supplies `.ddev/config.selenium-standalone-chrome.yaml` and
`.ddev/docker-compose.selenium-chrome.yaml` unchanged. The local installation
metadata omits machine paths and installation time. See the
[Apache License, version 2.0](LICENSES/Apache-2.0.txt).

## Dependencies

Composer downloads Drupal core, contributed modules and other libraries.
Docker images and npm dependencies are obtained separately. Their own terms
apply. Check the installed licenses before redistributing a built environment.
