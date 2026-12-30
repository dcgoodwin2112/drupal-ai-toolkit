<?php

declare(strict_types=1);

namespace Drupal\evalgate\EventSubscriber;

use Drupal\evalgate\ChallengeBuilder;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\HttpKernel\Event\ResponseEvent;
use Symfony\Component\HttpKernel\KernelEvents;

/**
 * Adds a challenge to a 403 on a route that requires a scope.
 */
final class ChallengeSubscriber implements EventSubscriberInterface {

  public function __construct(private readonly ChallengeBuilder $builder) {}

  public static function getSubscribedEvents(): array {
    return [KernelEvents::RESPONSE => 'onResponse'];
  }

  public function onResponse(ResponseEvent $event): void {
    $required = $event->getRequest()->attributes->get('_evalgate_required_scope');
    if ($event->getResponse()->getStatusCode() === 403 && $required !== NULL) {
      $event->getResponse()->headers->set('WWW-Authenticate', $this->builder->build($event->getRequest(), $required));
    }
  }

}
