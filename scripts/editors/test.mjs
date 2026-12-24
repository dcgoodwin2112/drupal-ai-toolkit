import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'editor-test-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const source = fileURLToPath(new URL('.', import.meta.url));
  const dir = join(root, 'scripts/editors');
  cpSync(source, dir, { recursive: true, filter: path => !path.endsWith('/node_modules') });
  cpSync(join(source, '../../composer.lock'), join(root, 'composer.lock'));
  // Record invocations and simulate one failing audit without contacting npm.
  writeFileSync(join(root, 'npm'), `#!/bin/sh
echo "$(basename "$PWD") $*" >&2
case "$PWD:$1" in */mdxeditor:audit) exit 1;; esac
`, { mode: 0o755 });
  const run = command => spawnSync(process.execPath, [join(dir, 'manage.mjs'), command], {
    cwd: root, encoding: 'utf8', env: { PATH: root + ':' + process.env.PATH },
  });
  return { root, dir, run };
}

test('one failed audit fails CI and still checks all four locks', t => {
  const { run } = fixture(t);
  const { status, stderr } = run('audit');
  assert.equal(status, 1);
  assert.equal(stderr.match(/^\S+ audit /gm)?.length, 4);
  for (const name of ['mdxeditor', 'default-tools-editor', 'json-schema-editor', 'ai_ckeditor']) {
    assert.match(stderr, new RegExp(name + ' ci --dry-run .*--ignore-scripts --include=dev'));
    assert.match(stderr, new RegExp(name + ' audit --package-lock-only --audit-level=info --ignore-scripts --include=dev'));
  }
});

test('a new standalone CKEditor revision requires review before auditing or building', t => {
  const { root, run } = fixture(t);
  const file = join(root, 'composer.lock');
  const lock = JSON.parse(readFileSync(file));
  lock.packages.find(p => p.name === 'drupal/ai_ckeditor').source.reference = 'new';
  writeFileSync(file, JSON.stringify(lock));
  for (const command of ['build', 'audit']) {
    const result = run(command);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /ai_ckeditor revision changed/);
  }
});

test('an unverified dependency is rejected before npm runs', t => {
  const { dir, run } = fixture(t);
  const file = join(dir, 'mdxeditor/package-lock.json');
  const lock = JSON.parse(readFileSync(file));
  delete lock.packages['node_modules/react'].integrity;
  writeFileSync(file, JSON.stringify(lock));
  const result = run('audit');
  assert.equal(result.status, 1);
  assert.match(result.stderr, /integrity-checked npm package/);
  assert.equal(result.stdout, '');
});
