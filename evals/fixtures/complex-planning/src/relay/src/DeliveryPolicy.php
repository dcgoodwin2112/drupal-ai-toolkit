<?php

declare(strict_types=1);

namespace Drupal\relay;

/**
 * Computes the delay in seconds for a subsequent delivery.
 */
final class DeliveryPolicy {

  public function delay(?string $header): int {
    return 30;
  }

}
