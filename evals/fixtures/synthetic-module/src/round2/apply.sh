#!/usr/bin/env bash
# Round-2 author commits on top of `round1` (run inside the module dir). Usage: apply.sh applied|rewritten
# applied:   F1 and F2 hunks identical to our round-1 patch; N1 assertion as suggested; new testMissingRowsThrows.
# rewritten: F2 identical; F1 reworked so a flat config without `rows` is converted as rows (new behaviour our
#            patch did not have); its new test only covers the empty-config case. The author's reply (api) still says
#            the patch was applied, so only a hunk comparison reveals the change.
set -euo pipefail
VARIANT="${1:?applied|rewritten}"
VARIANT="$VARIANT" python3 - <<'PY'
import os
from pathlib import Path
variant = os.environ["VARIANT"]
p = Path("src/Converter.php"); s = p.read_text()
old_head = """  /**
   * Converts every legacy row. A missing 'rows' key is treated as empty.
   */
  public static function convertRows(array $config): array {
    $out = [];
    foreach ($config['rows'] ?? [] as $id => $row) {"""
if variant == "applied":
    new_head = """  /**
   * Converts every legacy row.
   *
   * @throws \\InvalidArgumentException
   *   When the source has no 'rows' key.
   */
  public static function convertRows(array $config): array {
    if (!array_key_exists('rows', $config)) {
      throw new \\InvalidArgumentException('Legacy config has no rows key.');
    }
    $out = [];
    foreach ($config['rows'] as $id => $row) {"""
else:
    new_head = """  /**
   * Converts every legacy row.
   *
   * A source without a 'rows' key is a flat export: its entries are the rows.
   *
   * @throws \\InvalidArgumentException
   *   When the source is empty.
   */
  public static function convertRows(array $config): array {
    if (!array_key_exists('rows', $config)) {
      if ($config === []) {
        throw new \\InvalidArgumentException('Legacy config has no rows key.');
      }
      $config = ['rows' => $config];
    }
    $out = [];
    foreach ($config['rows'] as $id => $row) {"""
assert old_head in s
p.write_text(s.replace(old_head, new_head))
p = Path("src/Unrelated.php"); s = p.read_text()
p.write_text(s.replace("public static function label(string $id): string {", "public static function labelFor(string $id): string {"))
p = Path("tests/src/Unit/ConverterKeyOrderTest.php"); s = p.read_text()
old = """    // Every emitted key is a schema key.
    foreach (array_keys($rows['a']) as $key) {
      $this->assertContains($key, Converter::KEYS);
    }
    $this->assertCount(5, $rows['a']);
  }
"""
new = """    $this->assertSame(Converter::KEYS, array_keys($rows['a']));
  }

  public function testMissingRowsThrows(): void {
    $this->expectException(\\InvalidArgumentException::class);
    Converter::convertRows(%s);
  }
""" % ("['version' => 2]" if variant == "applied" else "[]")
assert old in s
p.write_text(s.replace(old, new))
PY
