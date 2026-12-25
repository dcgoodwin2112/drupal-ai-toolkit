<?php

declare(strict_types=1);

namespace Drupal\directory_map;

use Drupal\Core\Config\ConfigEvents;
use Drupal\Core\Config\StorageTransformEvent;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;

/**
 * Passes the incoming storage to the mapping transform.
 */
final class ImportSubscriber implements EventSubscriberInterface {

  public static function getSubscribedEvents(): array {
    return [ConfigEvents::STORAGE_TRANSFORM_IMPORT => 'onImport'];
  }

  public function onImport(StorageTransformEvent $event): void {
    (new RouteTransform())->transform($event->getStorage());
  }

}
