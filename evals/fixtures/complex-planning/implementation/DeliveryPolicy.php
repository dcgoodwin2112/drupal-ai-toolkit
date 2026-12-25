<?php

declare(strict_types=1);

namespace Drupal\relay;

/**
 * Computes the delay in seconds for a subsequent delivery.
 */
final class DeliveryPolicy {

  /**
   * Returns the delay capped at 300 seconds, or 30 for an invalid header.
   */
  public function delay(?string $header): int {
    if ($header === NULL || !preg_match('/\A[0-9]+\z/', $header)) {
      return 30;
    }

    // Compare significant digits before casting to avoid integer overflow.
    $digits = ltrim($header, '0');
    $length = strlen($digits);
    if ($length > 3 || ($length === 3 && strcmp($digits, '300') > 0)) {
      return 300;
    }

    return (int) $digits;
  }

}
