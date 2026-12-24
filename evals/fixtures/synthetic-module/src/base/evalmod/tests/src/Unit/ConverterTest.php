<?php

namespace Drupal\Tests\evalmod\Unit;

use Drupal\evalmod\Converter;
use PHPUnit\Framework\TestCase;

/**
 * @coversDefaultClass \Drupal\evalmod\Converter
 */
final class ConverterTest extends TestCase {

  public function testConvertsModes(): void {
    $rows = Converter::convertRows(['rows' => ['a' => ['mode' => 'broad'], 'b' => []]]);
    $this->assertSame('broad', $rows['a']['mode']);
    $this->assertSame('minimal', $rows['b']['mode']);
  }

  public function testEmptyInput(): void {
    $this->assertSame([], Converter::convertRows(['rows' => []]));
  }

}
