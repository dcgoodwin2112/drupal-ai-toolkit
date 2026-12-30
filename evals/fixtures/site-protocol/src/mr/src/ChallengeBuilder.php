<?php

declare(strict_types=1);

namespace Drupal\evalgate;

use Drupal\Core\Url;
use Symfony\Component\HttpFoundation\Request;

/**
 * Builds the WWW-Authenticate value for a request that lacks a scope.
 */
final class ChallengeBuilder {

  public function build(Request $request, string $required): string {
    return sprintf(
      'Bearer error="insufficient_scope", scope="%s", resource_metadata="%s"',
      $required,
      Url::fromRoute('evalgate.metadata', [], ['absolute' => TRUE])->toString(),
    );
  }

}
