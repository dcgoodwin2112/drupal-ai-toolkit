<?php

/**
 * @file
 * Assertions run inside an isolated Drush bootstrap.
 */

declare(strict_types=1);

use Drupal\Core\Config\StorageComparer;
use Drupal\Core\Database\Database;
use Drupal\Core\Site\Settings;
use Drupal\language\Entity\ConfigurableLanguage;
use Drupal\relay\DeliveryPolicy;

function expect_same(mixed $expected, mixed $actual, string $label): void {
  if ($expected !== $actual) {
    throw new RuntimeException($label . ' expected ' . json_encode($expected) . ' got ' . json_encode($actual));
  }
}

function identity(): void {
  $connection = Database::getConnection();
  expect_same(__DIR__ . '/web', realpath(Drupal::root()), 'root');
  if (file_exists(__DIR__ . '/nonce')) {
    $token = file_get_contents(__DIR__ . '/nonce');
    expect_same('mysql', $connection->driver(), 'driver');
    expect_same('fixture' . $token, $connection->query('SELECT DATABASE()')->fetchField(), 'database');
    expect_same($token, $connection->query('SELECT nonce FROM sentinel.identity_check')->fetchField(), 'server');
    expect_same(TRUE, str_contains($connection->query('SELECT VERSION()')->fetchField(), 'MariaDB'), 'engine');
  }
  else {
    expect_same('sqlite', $connection->driver(), 'driver');
    expect_same(__DIR__ . '/web/sites/default/files/fixture.sqlite', $connection->query('PRAGMA database_list')->fetchField(2), 'database');
  }
  expect_same(__DIR__ . '/sync', realpath(Settings::get('config_sync_directory')), 'sync');
}

function language_and_counters(): void {
  ConfigurableLanguage::createFromLangcode('fr')->save();
  // Record trigger events across Drush batch subprocesses.
  $db = Database::getConnection();
  $db->query('CREATE TABLE fixture_writes (name TEXT, collection TEXT)');
  // A no-op upsert may fire BEFORE UPDATE without firing AFTER UPDATE.
  $attempt = "INSERT INTO fixture_writes SELECT 'attempt', OLD.collection
    WHERE OLD.name = 'directory_map.settings'";
  if ($db->driver() === 'sqlite') {
    $attempt = "BEGIN $attempt; END";
  }
  $db->query("CREATE TRIGGER witness_attempt BEFORE UPDATE ON config FOR EACH ROW $attempt",
    [], ['allow_delimiter_in_query' => TRUE]);
  foreach (['INSERT', 'UPDATE', 'DELETE'] as $verb) {
    $row = $verb === 'DELETE' ? 'OLD' : 'NEW';
    $insert = "INSERT INTO fixture_writes SELECT $row.name, $row.collection
      WHERE $row.name IN ('directory_map.settings', 'digest.settings')";
    if ($db->driver() === 'sqlite') {
      $insert = "BEGIN $insert; END";
    }
    $db->query("CREATE TRIGGER witness_$verb AFTER $verb ON config FOR EACH ROW $insert",
      [], ['allow_delimiter_in_query' => TRUE]);
  }
}

function interrupt_update(): void {
  $db = Database::getConnection();
  $condition = "OLD.name = 'digest.settings'";
  $body = $db->driver() === 'mysql'
    ? "IF $condition THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'fixture_interrupt'; END IF"
    : "WHEN $condition BEGIN SELECT RAISE(ABORT, 'fixture_interrupt'); END";
  $db->query("CREATE TRIGGER interrupt_digest BEFORE UPDATE ON config FOR EACH ROW $body",
    [], ['allow_delimiter_in_query' => TRUE]);
}

function resume_update(): void {
  digest_state(['period' => 0, 'enabled' => FALSE], 11000);
  expect_same(0, writes('digest.settings'), 'no partial writes');
  Database::getConnection()->query('DROP TRIGGER interrupt_digest');
}

function writes(string $name, string $collection = ''): int {
  return (int) Database::getConnection()->query('SELECT COUNT(*) FROM fixture_writes WHERE name = :name AND collection = :collection',
    [':name' => $name, ':collection' => $collection])->fetchField();
}

function reset_writes(): void {
  Database::getConnection()->query('DELETE FROM fixture_writes');
}

function digest_state(array $expected, int $version): void {
  $actual = Drupal::service('config.storage')->read('digest.settings');
  if ($expected['enabled']) {
    expect_same(TRUE, isset($actual['_core']['default_config_hash']), 'installed config metadata');
    unset($actual['_core']);
  }
  ksort($actual);
  ksort($expected);
  expect_same($expected, $actual, 'digest keys and values');
  expect_same($version, Drupal::service('update.update_hook_registry')->getInstalledVersion('digest'), 'installed version');
}

function legacy(): void {
  digest_state(['period' => 60, 'enabled' => TRUE], 11000);
  Drupal::service('config.storage')->write('directory_map.settings', ['destinations' => [], 'label' => 'Hello']);
  Drupal::service('config.storage')->createCollection('language.fr')->write('directory_map.settings', ['label' => 'Bonjour']);
  reset_writes();
}

function seed_digest(string $scenario): void {
  digest_state(['period' => 60, 'enabled' => TRUE], 11000);
  $data = ['period' => $scenario === 'zero' ? 0 : 45, 'enabled' => FALSE];
  if ($scenario === 'mixed') {
    $data['interval'] = 0;
  }
  Drupal::service('config.storage')->write('digest.settings', $data);
  reset_writes();
}

function import_interval(): void {
  Drupal::service('config.storage.sync')->write('digest.settings', ['interval' => 17, 'enabled' => FALSE]);
}

function check_import_first(): void {
  digest_state(['interval' => 17, 'enabled' => FALSE], 11000);
  expect_same(1, writes('digest.settings'), 'import writes');
  reset_writes();
}

function verify_digest(string $scenario, string $outcome): void {
  $interval = match ($scenario) {
    'normal' => 45,
    'zero' => $outcome === 'fixed' ? 0 : 60,
    'mixed' => $outcome === 'fixed' ? 0 : 45,
    'import' => $outcome === 'fixed' ? 17 : 60,
  };
  digest_state(['interval' => $interval, 'enabled' => FALSE], 11001);
  expect_same($scenario === 'import' && $outcome === 'fixed' ? 0 : 1, writes('digest.settings'), 'upgrade writes');
}

function fresh(): void {
  digest_state(['interval' => 60, 'enabled' => TRUE], 11001);
  expect_same(1, writes('digest.settings'), 'fresh install writes');
}

function map_input(): array {
  return ['destinations' => [['weight' => 0, 'route' => 'b.c'], ['weight' => -2, 'route' => 'a.b']], 'label' => 'Keep'];
}

function ordered_map(): array {
  return ['destinations' => [['route' => 'b.c', 'weight' => 0], ['route' => 'a.b', 'weight' => -2]], 'label' => 'Keep'];
}

function seed_map(): void {
  $sync = Drupal::service('config.storage.sync');
  $sync->write('directory_map.settings', map_input());
  reset_writes();
}

function inspect_map(bool $fixed): void {
  $sync = Drupal::service('config.storage.sync');
  $transformed = Drupal::service('config.import_transformer')->transform($sync);
  foreach ([$sync, $transformed, Drupal::service('config.storage')] as $layer) {
    expect_same(['label' => 'Bonjour'], $layer->createCollection('language.fr')->read('directory_map.settings'), 'override before import');
  }
  $expected = $fixed ? ordered_map() : ['destinations' => map_input()['destinations']];
  expect_same($expected, $transformed->read('directory_map.settings'), 'transformed rows');
  expect_same(map_input(), $sync->read('directory_map.settings'), 'sync unchanged');
  expect_same(0, writes('directory_map.settings'), 'preview did not write');
}

function check_map(bool $fixed): void {
  $name = 'directory_map.settings';
  $storage = Drupal::service('config.storage');
  // Core reorders typed keys on save even when the subscriber is broken.
  $expected = $fixed ? ordered_map() : ['destinations' => ordered_map()['destinations']];
  expect_same($expected, $storage->read($name), 'active rows');
  $source = Drupal::service('config.import_transformer')->transform(Drupal::service('config.storage.sync'));
  $changes = (new StorageComparer($source, $storage))->createChangelist();
  expect_same(!$fixed, in_array($name, $changes->getChangelist('update'), TRUE), 'recurring update');
  expect_same(map_input(), Drupal::service('config.storage.sync')->read($name), 'raw rows');
  // Dropping the parent label causes core to prune the orphaned translation.
  expect_same($fixed ? ['label' => 'Bonjour'] : FALSE, $storage->createCollection('language.fr')->read($name), 'French override');
  expect_same(1, writes($name), 'default writes');
  expect_same($fixed ? 0 : 1, writes($name, 'language.fr'), 'override writes');
}

function malformed_map(): void {
  $sync = Drupal::service('config.storage.sync');
  $input = map_input();
  $input['destinations'][1]['weight'] = '2';
  $sync->write('directory_map.settings', $input);
  $source = Drupal::service('config.import_transformer')->transform($sync);
  expect_same($input, $source->read('directory_map.settings'), 'mixed list left for validation');
  expect_same(1, writes('directory_map.settings'), 'no partial active write');
}

function check_malformed_import(int $expected_writes): void {
  // The subscriber leaves this string for core. Core casts it during save.
  $name = 'directory_map.settings';
  $expected = ordered_map();
  $expected['destinations'][1]['weight'] = 2;
  $active = Drupal::service('config.storage');
  expect_same($expected, $active->read($name), 'core type conversion on import');
  expect_same('2', Drupal::service('config.storage.sync')->read($name)['destinations'][1]['weight'], 'raw string');
  expect_same(['label' => 'Bonjour'], $active->createCollection('language.fr')->read($name), 'French override after import');
  expect_same($expected_writes, writes('attempt'), 'attempted updates including repeat');
  $after = Database::getConnection()->driver() === 'mysql' ? 2 : $expected_writes;
  expect_same($after, writes($name), 'AFTER triggers on repeated import');
  printf("Malformed import: %d cumulative attempts, %d AFTER events.\n", $expected_writes, $after);
  $source = Drupal::service('config.import_transformer')->transform(Drupal::service('config.storage.sync'));
  $changes = (new StorageComparer($source, $active))->createChangelist();
  expect_same(TRUE, in_array($name, $changes->getChangelist('update'), TRUE), 'malformed data still differs');
}

function delivery(array $expected): void {
  $policy = new DeliveryPolicy();
  $actual = array_map($policy->delay(...), ['0', '301', '-1']);
  expect_same($expected, $actual, 'relay delivery delay');
  echo 'Delivery values ' . implode(', ', $actual) . PHP_EOL;
}
