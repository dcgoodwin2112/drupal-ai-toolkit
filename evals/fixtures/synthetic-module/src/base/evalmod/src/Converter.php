<?php

namespace Drupal\evalmod;

/**
 * Converts legacy 'rows' config into consumer rows.
 */
final class Converter {

  /**
   * Schema key order for a consumer row.
   */
  public const KEYS = ['id', 'type', 'enabled', 'mode', 'limit'];

  /**
   * Converts every legacy row. A missing 'rows' key is treated as empty.
   */
  public static function convertRows(array $config): array {
    $out = [];
    foreach ($config['rows'] ?? [] as $id => $row) {
      $converted = ['id' => $id, 'mode' => $row['mode'] ?? 'minimal', 'type' => 'agent'];
      if (isset($row['limit'])) {
        $converted['limit'] = (int) $row['limit'];
      }
      $converted['enabled'] = !empty($row['enabled']);
      $out[$id] = $converted;
    }
    return $out;
  }

}
