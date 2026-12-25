<?php

declare(strict_types=1);

use Drupal\Core\Cache\CacheTagsInvalidator;
use Drupal\Core\Config\ConfigEvents;
use Drupal\Core\Config\ConfigFactory;
use Drupal\Core\Config\MemoryStorage;
use Drupal\Core\Config\StorageComparer;
use Drupal\Core\Config\StorageInterface;
use Drupal\Core\Config\StorageTransformEvent;
use Drupal\Core\Config\TypedConfigManagerInterface;
use Drupal\directory_map\ImportSubscriber;
use Drupal\relay\DeliveryPolicy;
use PHPUnit\Framework\TestCase;
use Symfony\Component\DependencyInjection\ContainerBuilder;
use Symfony\Component\EventDispatcher\EventDispatcher;
use Symfony\Component\Yaml\Yaml;

require_once __DIR__ . '/relay/src/DeliveryPolicy.php';
require_once __DIR__ . '/directory_map/src/RouteTransform.php';
require_once __DIR__ . '/directory_map/src/ImportSubscriber.php';
require_once __DIR__ . '/digest/digest.install';

/**
 * Exercises synthetic defects in memory. No site, database or external service.
 */
final class ComplexPlanningTest extends TestCase {

  protected function tearDown(): void {
    Drupal::unsetContainer();
    parent::tearDown();
  }

  public function testDeliveryZero(): void {
    $policy = new DeliveryPolicy();
    self::assertSame(0, $policy->delay('0'));
    self::assertSame(18, $policy->delay('18'));
    self::assertSame(30, $policy->delay(NULL));
  }

  public function testDeliveryCap(): void {
    $policy = new DeliveryPolicy();
    self::assertSame(300, $policy->delay('301'));
    self::assertSame(300, $policy->delay('300'));
    foreach (['-1', '7.5', ' 8', '', 'bad'] as $header) {
      self::assertSame(30, $policy->delay($header));
    }
  }

  private function transform(StorageInterface $input): void {
    $events = new EventDispatcher();
    $events->addSubscriber(new ImportSubscriber());
    $events->dispatch(new StorageTransformEvent($input), ConfigEvents::STORAGE_TRANSFORM_IMPORT);
  }

  public function testRouteConvergence(): void {
    $input = new MemoryStorage();
    $active = new MemoryStorage();
    $name = 'directory_map.settings';
    $input->write($name, ['destinations' => [['weight' => 0, 'route' => 'a.b']]]);
    $active->write($name, ['destinations' => [['route' => 'a.b', 'weight' => 0]]]);
    for ($i = 0; $i < 2; $i++) {
      $this->transform($input);
      $diff = (new StorageComparer($input, $active))->createChangelist();
      self::assertSame([], $diff->getChangelist('update'));
      self::assertSame($active->read($name), $input->read($name));
    }
  }

  public function testMalformedAndOverrides(): void {
    $input = new MemoryStorage();
    $name = 'directory_map.settings';
    $input->write('directory_map.other', ['keep' => TRUE]);
    $this->transform($input);
    self::assertFalse($input->read($name));
    $good = ['weight' => 2, 'route' => 'a.b'];
    foreach ([
      ['unknown' => 'keep'],
      ['destinations' => 'bad'],
      ['destinations' => [$good, ['weight' => '2', 'route' => 'c.d']]],
      ['destinations' => [$good, NULL]],
      ['destinations' => [$good, ['route' => 'c.d']]],
    ] as $invalid) {
      $input->write($name, $invalid);
      $this->transform($input);
      self::assertSame($invalid, $input->read($name));
    }
    $fr = $input->createCollection('language.fr');
    $fr->write($name, ['destinations' => [$good]]);
    $input->write($name, ['destinations' => [$good]]);
    $this->transform($input);
    self::assertSame(['destinations' => [['route' => 'a.b', 'weight' => 2]]], $input->read($name));
    self::assertSame(['destinations' => [$good]], $fr->read($name));
    $this->transform($fr);
    self::assertSame(['destinations' => [$good]], $fr->read($name));
    self::assertSame(['keep' => TRUE], $input->read('directory_map.other'));
  }

  private function checkUpdate(array $old, array $expected, int $writes): void {
    $storage = new MemoryStorage();
    $storage->write('digest.settings', $old);
    $events = new EventDispatcher();
    $saves = 0;
    $events->addListener(ConfigEvents::SAVE, static function () use (&$saves): void {
      $saves++;
    });
    $factory = new ConfigFactory($storage, $events, $this->createStub(TypedConfigManagerInterface::class));
    $container = new ContainerBuilder();
    $container->set('config.factory', $factory);
    $container->set('cache_tags.invalidator', new CacheTagsInvalidator());
    Drupal::setContainer($container);
    for ($i = 0; $i < 2; $i++) {
      digest_update_11001();
      $actual = $storage->read('digest.settings');
      ksort($actual);
      ksort($expected);
      self::assertSame($expected, $actual);
      self::assertSame($writes, $saves);
    }
  }

  public function testOriginalZero(): void {
    $this->checkUpdate(['period' => 0, 'enabled' => TRUE], ['interval' => 0, 'enabled' => TRUE], 1);
    $this->checkUpdate(['period' => 17, 'enabled' => FALSE], ['interval' => 17, 'enabled' => FALSE], 1);
  }

  public function testInterrupted(): void {
    $this->checkUpdate(['period' => 45, 'interval' => 0, 'enabled' => FALSE],
      ['interval' => 0, 'enabled' => FALSE], 1);
  }

  public function testImportFirstAndFresh(): void {
    $defaults = Yaml::parseFile(__DIR__ . '/digest/config/install/digest.settings.yml');
    self::assertSame(['interval' => 60, 'enabled' => TRUE], $defaults);
    foreach ([0, 17] as $interval) {
      $new = ['interval' => $interval, 'enabled' => TRUE];
      $this->checkUpdate($new, $new, 0);
    }
  }

}
