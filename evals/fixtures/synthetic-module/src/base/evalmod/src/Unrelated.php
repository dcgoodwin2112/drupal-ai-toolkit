<?php

namespace Drupal\evalmod;

/**
 * Unrelated helper used by the UI; not part of issue #1000001.
 */
final class Unrelated {

  public static function labelFor(string $id): string {
    return ucfirst(str_replace('_', ' ', $id));
  }

}
