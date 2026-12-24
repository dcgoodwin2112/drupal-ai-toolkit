// Audit the exact dependency sets used to build the locked Drupal AI sources.
import { execFileSync } from 'node:child_process';
import {
  copyFileSync, cpSync, lstatSync, mkdtempSync, readFileSync, realpathSync,
  rmSync, writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const root = resolve(here, '../..');
const revisions = {
  ai: '14b5f7d70114d4e7b118804229aa1609a3c17afa',
  ai_ckeditor: '38ab53202e0e3e511a0b0be0fb7f7ec143b06492',
};
const editors = [
  ['ai/ui/mdxeditor', 'dist', ['assets/main.js', 'assets/index.css']],
  ['ai/ui/default-tools-editor', 'dist', ['assets/main.js', 'assets/index.css']],
  ['ai/ui/json-schema-editor', 'dist', ['ai-json-schema.js']],
  ['ai/modules/ai_ckeditor', 'js/build', ['ai_balloon_menu.js', 'aickeditor.js']],
  // Drupal discovers the standalone module first. It also builds UMD assets.
  ['ai_ckeditor', 'js/build', ['ai_balloon_menu.js', 'aickeditor.js', 'ai_balloon_menu.umd.js', 'aickeditor.umd.js']],
];
const locks = new Set(editors.map(([project]) => basename(project)));

function checkInputs() {
  const lock = JSON.parse(readFileSync(join(root, 'composer.lock')));
  for (const [name, revision] of Object.entries(revisions)) {
    const pkg = lock.packages.find(p => p.name === 'drupal/' + name);
    if (pkg?.source?.reference !== revision) {
      throw new Error(name + ' revision changed. Review editor manifests before updating the pin.');
    }
  }
  for (const project of locks) {
    const dir = join(here, project);
    const npmLock = JSON.parse(readFileSync(join(dir, 'package-lock.json')));
    const pkg = JSON.parse(readFileSync(join(dir, 'package.json')));
    if (!npmLock.packages?.[''] || npmLock.name !== pkg.name) {
      throw new Error('Wrong editor lockfile for ' + project);
    }
    for (const [name, entry] of Object.entries(npmLock.packages)) {
      if (name && (!entry.integrity || !entry.resolved?.startsWith('https://registry.npmjs.org/'))) {
        throw new Error('Expected an integrity-checked npm package: ' + name);
      }
    }
  }
}

function npm(dir, ...args) {
  const stdio = args.includes('--dry-run') ? ['ignore', 'ignore', 'inherit'] : 'inherit';
  execFileSync('npm', [...args, '--ignore-scripts', '--include=dev'], { cwd: dir, stdio });
}

function audit() {
  // Visit all four locks even if an earlier registry request or audit fails.
  for (const project of locks) {
    const dir = join(here, project);
    console.log('Auditing ' + project);
    try {
      npm(dir, 'ci', '--dry-run', '--no-fund', '--no-audit', '--loglevel=error', '--no-progress');
      npm(dir, 'audit', '--package-lock-only', '--audit-level=info');
    } catch (error) {
      console.error(project + ': ' + error.message);
      process.exitCode = 1;
    }
  }
}

const contrib = join(root, 'web/modules/contrib');
function git(name, ...args) {
  return execFileSync('git', ['-C', join(contrib, name), ...args], { maxBuffer: 32 * 1024 * 1024 });
}

function exportSources(temp) {
  for (const [name, revision] of Object.entries(revisions)) {
    const paths = name === 'ai'
      ? editors.map(([path]) => path).filter(path => path.startsWith('ai/')).map(path => path.slice(3))
      : ['js', 'icons', 'webpack.config.js', 'package.json', 'package-lock.json'];
    const module = join(contrib, name);
    if (realpathSync(module) !== module || git(name, 'rev-parse', 'HEAD').toString().trim() !== revision ||
        git(name, 'status', '--porcelain', '--', ...paths).length) {
      throw new Error('Use a clean editor checkout at the locked revision of ' + name);
    }
    const input = git(name, 'archive', '--prefix=' + name + '/', revision, '--', ...paths);
    execFileSync('tar', ['-xf', '-', '-C', temp], { input });
  }
  // Share one dependency lock only while both upstream package pairs agree.
  for (const file of ['package.json', 'package-lock.json']) {
    const bundled = readFileSync(join(temp, 'ai/modules/ai_ckeditor', file));
    if (!bundled.equals(readFileSync(join(temp, 'ai_ckeditor', file)))) {
      throw new Error('Review divergent CKEditor dependencies: ' + file);
    }
  }
}

function build() {
  const temp = mkdtempSync(join(tmpdir(), 'drupal-ai-editors-'));
  try {
    exportSources(temp);
    for (const [project, output, required] of editors) {
      console.log('Building ' + project);
      const dir = join(temp, project);
      for (const file of ['package.json', 'package-lock.json']) {
        copyFileSync(join(here, basename(project), file), join(dir, file));
      }
      if (project === 'ai/modules/ai_ckeditor') {
        // The upstream webpack config imports two unused helpers from the old toolchain.
        const file = join(dir, 'webpack.config.js');
        const original = readFileSync(file, 'utf8');
        const line = "const { styles, builds } = require('@ckeditor/ckeditor5-dev-utils');";
        if (!original.includes(line)) throw new Error('Review CKEditor webpack config');
        writeFileSync(file, original.replace(line, ''));
      }
      npm(dir, 'ci', '--no-fund', '--no-audit');
      if (project === 'ai/ui/mdxeditor') {
        // Apply the checked-in typeahead patch explicitly, with lifecycle scripts disabled.
        execFileSync(join(dir, 'node_modules/.bin/patch-package'), ['--error-on-fail'],
          { cwd: dir, stdio: 'inherit' });
      }
      npm(dir, 'run', 'build');
      for (const file of required) {
        const stat = lstatSync(join(dir, output, file));
        if (!stat.isFile() || !stat.size) throw new Error('Missing editor output: ' + file);
      }
    }

    // Publish only ignored assets, after all builds have succeeded.
    for (const [project, output] of editors) {
      const [name, ...parts] = join(project, output).split('/');
      const dest = join(contrib, project, output);
      git(name, 'check-ignore', '-q', parts.join('/') + '/');
      if (git(name, 'ls-files', '--', parts.join('/')).length) {
        throw new Error('Refusing to overwrite tracked editor assets');
      }
      let path = join(contrib, name);
      for (const part of parts) {
        path = join(path, part);
        if (lstatSync(path, { throwIfNoEntry: false })?.isSymbolicLink()) {
          throw new Error('Refusing a linked output directory: ' + path);
        }
      }
      cpSync(join(temp, project, output), dest, { recursive: true, filter(src, target) {
        if (lstatSync(src).isSymbolicLink() || lstatSync(target, { throwIfNoEntry: false })?.isSymbolicLink()) {
          throw new Error('Refusing a linked asset: ' + target);
        }
        return true;
      } });
    }
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

checkInputs();
switch (process.argv[2]) {
  case 'audit': audit(); break;
  case 'build': build(); break;
  default: throw new Error('Usage: node scripts/editors/manage.mjs audit|build');
}
