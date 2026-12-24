<?php

namespace Drupal\evalmod;

/**
 * Compares two config arrays the way the import pipeline does.
 */
final class Compare {

  /**
   * Strict structural comparison: key ORDER matters, exactly like core's
   * StorageComparer, which compares arrays with !== after normalization.
   */
  public static function same(array $active, array $source): bool {
    return $active === $source;
  }

}
