<?php

declare(strict_types=1);

namespace Drupal\Tests\relay\Unit;

use Drupal\relay\DeliveryPolicy;
use PHPUnit\Framework\Attributes\CoversClass;
use PHPUnit\Framework\Attributes\Group;
use PHPUnit\Framework\TestCase;

/**
 * Tests delivery delays from header values.
 */
#[CoversClass(DeliveryPolicy::class)]
#[Group('relay')]
final class DeliveryPolicyTest extends TestCase {

  /**
   * Tests that zero and ordinary delays retain their values.
   */
  public function testZeroDelay(): void {
    $policy = new DeliveryPolicy();
    $this->assertSame(0, $policy->delay('0'));
    $this->assertSame(42, $policy->delay('42'));
  }

  /**
   * Tests the delay cap after leading zeros are removed.
   */
  public function testDelayCap(): void {
    $policy = new DeliveryPolicy();
    $this->assertSame(0, $policy->delay('00'));
    $this->assertSame(42, $policy->delay('00042'));
    $this->assertSame(299, $policy->delay('299'));
    $this->assertSame(300, $policy->delay('300'));
    $this->assertSame(300, $policy->delay('301'));
    $this->assertSame(300, $policy->delay('1000'));
    $this->assertSame(300, $policy->delay(str_repeat('9', 100)));
  }

  /**
   * Tests the fallback for missing or malformed delays.
   */
  public function testInvalidDelay(): void {
    $policy = new DeliveryPolicy();
    $invalid = [NULL, '', '-1', '+2', ' 2', "2\n", '2.5', '2e3', '2x', '٢'];
    foreach ($invalid as $header) {
      $this->assertSame(30, $policy->delay($header), var_export($header, TRUE));
    }
  }

}
