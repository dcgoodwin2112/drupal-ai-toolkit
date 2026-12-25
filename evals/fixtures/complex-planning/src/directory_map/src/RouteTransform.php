<?php

declare(strict_types=1);

namespace Drupal\directory_map;

use Drupal\Core\Config\StorageInterface;

/**
 * Normalizes the incoming storage before import validation.
 */
final class RouteTransform {

  public function transform(StorageInterface $source): void {
    $name = 'directory_map.settings';
    $data = $source->read($name);
    if (!$data) {
      return;
    }
    $items = [];
    foreach ($data['destinations'] ?? [] as $row) {
      $items[] = ['weight' => (int) ($row['weight'] ?? 0), 'route' => $row['route'] ?? ''];
    }
    $source->write($name, ['destinations' => $items]);
  }

}
