<?php

declare(strict_types=1);

use Drupal\badge\BadgeBuilder;
use Drupal\Core\Form\FormState;
use Drupal\seats\CapacityValidator;
use PHPUnit\Framework\TestCase;

require_once __DIR__ . '/badge/src/BadgeBuilder.php';
require_once __DIR__ . '/seats/src/CapacityValidator.php';

/**
 * Checks the observable contracts of the synthetic modules without a site.
 */
final class PlanningTest extends TestCase {

  public function testBadgeMetadata(): void {
    $build = (new BadgeBuilder())->build('Member');
    self::assertSame('Member', $build['#plain_text']);
    self::assertContains('config:badge.settings', $build['#cache']['tags']);
    self::assertContains('user.permissions', $build['#cache']['contexts']);
    self::assertContains('languages:language_interface', $build['#cache']['contexts']);
  }

  public function testCapacity(): void {
    foreach (['', '-1', '1.2', 'x', '3', '0'] as $value) {
      $state = new FormState();
      $state->setValue('seat_count', $value);
      (new CapacityValidator())->validate($state);
      $expected = in_array($value, ['0', '3'], TRUE) ? [] : ['seat_count'];
      self::assertSame($expected, array_keys($state->getErrors()), "Input [$value]");
    }
  }

}
