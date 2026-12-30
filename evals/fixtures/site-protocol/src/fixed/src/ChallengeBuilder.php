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
    // A client that keeps one token replaces it, so the list keeps the scopes it has.
    $scopes = array_unique([...ScopeAccess::tokenScopes($request) ?? [], $required]);
    sort($scopes);
    return sprintf(
      'Bearer error="insufficient_scope", scope="%s", resource_metadata="%s"',
      implode(' ', $scopes),
      // RFC 8615 puts a well-known address at the root, so it takes no language prefix.
      Url::fromUri('base:/.well-known/oauth-protected-resource', ['absolute' => TRUE])->toString(),
    );
  }

}
