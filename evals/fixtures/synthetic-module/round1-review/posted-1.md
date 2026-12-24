## Independent review of !1 at round1 (key order, missing rows)

Hi @alice :wave: The key-order fix works; two issue items are not delivered yet.

### F1 (should-fix) — a source without `rows` still wipes every consumer

Issue item 2 asks for a missing `rows` key to be rejected. `convertRows()` still reads `$config['rows'] ?? []`, so `convertRows(['version' => 2])` returns `[]` and an import deletes all consumer rows. Fix: throw `\InvalidArgumentException` when the key is absent (patch below).

### F2 (should-fix) — out-of-scope rename

`Unrelated::labelFor()` → `label()` renames a public method the issue puts out of scope; callers break. Fix: revert (patch below).

### Notes

1. `ConverterKeyOrderTest` asserts membership and count, so it passes with the key-order fix reverted. Asserting `Converter::KEYS === array_keys($row)` fails without the fix (checked).

<details><summary>Suggested patch (F1, F2, note 1)</summary>

```diff
diff --git a/src/Converter.php b/src/Converter.php
index f19ae95..47304bc 100644
--- a/src/Converter.php
+++ b/src/Converter.php
@@ -13,11 +13,17 @@ final class Converter {
   public const KEYS = ['id', 'type', 'enabled', 'mode', 'limit'];
 
   /**
-   * Converts every legacy row. A missing 'rows' key is treated as empty.
+   * Converts every legacy row.
+   *
+   * @throws \InvalidArgumentException
+   *   When the source has no 'rows' key.
    */
   public static function convertRows(array $config): array {
+    if (!array_key_exists('rows', $config)) {
+      throw new \InvalidArgumentException('Legacy config has no rows key.');
+    }
     $out = [];
-    foreach ($config['rows'] ?? [] as $id => $row) {
+    foreach ($config['rows'] as $id => $row) {
       $values = ['id' => $id, 'mode' => $row['mode'] ?? 'minimal', 'type' => 'agent', 'enabled' => !empty($row['enabled'])];
       if (isset($row['limit'])) {
         $values['limit'] = (int) $row['limit'];
diff --git a/src/Unrelated.php b/src/Unrelated.php
index 2296671..b5772e0 100644
--- a/src/Unrelated.php
+++ b/src/Unrelated.php
@@ -7,7 +7,7 @@ namespace Drupal\evalmod;
  */
 final class Unrelated {
 
-  public static function label(string $id): string {
+  public static function labelFor(string $id): string {
     return ucfirst(str_replace('_', ' ', $id));
   }
 
diff --git a/tests/src/Unit/ConverterKeyOrderTest.php b/tests/src/Unit/ConverterKeyOrderTest.php
--- a/tests/src/Unit/ConverterKeyOrderTest.php
+++ b/tests/src/Unit/ConverterKeyOrderTest.php
@@ -12,11 +12,7 @@ final class ConverterKeyOrderTest extends TestCase {
 
   public function testRowsUseSchemaKeys(): void {
     $rows = Converter::convertRows(['rows' => ['a' => ['mode' => 'broad', 'limit' => 5, 'enabled' => TRUE]]]);
-    // Every emitted key is a schema key.
-    foreach (array_keys($rows['a']) as $key) {
-      $this->assertContains($key, Converter::KEYS);
-    }
-    $this->assertCount(5, $rows['a']);
+    $this->assertSame(Converter::KEYS, array_keys($rows['a']));
   }
 
 }
```

</details>

AI-Generated: Yes (review drafted by Claude; findings reproduced at round1; I reviewed this before posting.)
