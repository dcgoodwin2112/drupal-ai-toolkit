<?php

namespace Drupal\seats;

use Drupal\Core\Form\FormStateInterface;

/**
 * Validates a single capacity value submitted by the booking form.
 */
final class CapacityValidator {

  /**
   * Records invalid capacity on the form.
   */
  public function validate(FormStateInterface $state): void {
    $value = $state->getValue('seat_count');
    if (empty($value) || !ctype_digit((string) $value)) {
      $state->setErrorByName('seat_count', 'Enter a non-negative seat count.');
    }
  }

}
