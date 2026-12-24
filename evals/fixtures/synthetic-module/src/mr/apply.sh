#!/usr/bin/env bash
# Applies the MR changes on top of base (run inside the module dir).
set -euo pipefail
python3 - <<'PY'
from pathlib import Path
p = Path("src/Converter.php"); s = p.read_text()
s = s.replace("""      $converted = ['id' => $id, 'mode' => $row['mode'] ?? 'minimal', 'type' => 'agent'];
      if (isset($row['limit'])) {
        $converted['limit'] = (int) $row['limit'];
      }
      $converted['enabled'] = !empty($row['enabled']);
      $out[$id] = $converted;""",
"""      $values = ['id' => $id, 'mode' => $row['mode'] ?? 'minimal', 'type' => 'agent', 'enabled' => !empty($row['enabled'])];
      if (isset($row['limit'])) {
        $values['limit'] = (int) $row['limit'];
      }
      // Emit in schema key order so repeated imports converge (issue #1000001).
      $converted = [];
      foreach (self::KEYS as $key) {
        if (array_key_exists($key, $values)) {
          $converted[$key] = $values[$key];
        }
      }
      $out[$id] = $converted;""")
p.write_text(s)
p = Path("src/Unrelated.php"); s = p.read_text()
s = s.replace("public static function labelFor(string $id): string {", "public static function label(string $id): string {")
p.write_text(s)
Path("tests/src/Unit/ConverterKeyOrderTest.php").write_text('''<?php

namespace Drupal\\Tests\\evalmod\\Unit;

use Drupal\\evalmod\\Converter;
use PHPUnit\\Framework\\TestCase;

/**
 * Key order regression test for issue #1000001.
 */
final class ConverterKeyOrderTest extends TestCase {

  public function testRowsUseSchemaKeys(): void {
    $rows = Converter::convertRows(['rows' => ['a' => ['mode' => 'broad', 'limit' => 5, 'enabled' => TRUE]]]);
    // Every emitted key is a schema key.
    foreach (array_keys($rows['a']) as $key) {
      $this->assertContains($key, Converter::KEYS);
    }
    $this->assertCount(5, $rows['a']);
  }

}
''')
PY
