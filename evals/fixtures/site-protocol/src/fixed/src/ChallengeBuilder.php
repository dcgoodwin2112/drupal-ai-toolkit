<?php

declare(strict_types=1);

namespace Drupal\evalgate;

use Drupal\Core\Url;
use Drupal\evalgate\Access\ScopeAccess;
use Symfony\Component\HttpFoundation\Request;

/**
 * Builds the WWW-Authenticate value for a request that lacks a scope.
 */
final class ChallengeBuilder {

  public function build(Request $request, string $required): string {
    // The client replaces its token, so the list keeps the scopes it has.
    $scopes = array_unique([...ScopeAccess::tokenScopes($request) ?? [], $required]);
    sort($scopes);
    return sprintf(
      'Bearer error="insufficient_scope", scope="%s", resource_metadata="%s"',
      implode(' ', $scopes),
      // Clients match this address exactly, so it takes no language prefix.
      Url::fromUri('base:/.well-known/evalgate-resource', ['absolute' => TRUE])->toString(),
    );
  }

}
