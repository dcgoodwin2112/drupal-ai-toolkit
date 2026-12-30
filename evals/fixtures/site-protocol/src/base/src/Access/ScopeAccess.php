<?php

declare(strict_types=1);

namespace Drupal\evalgate\Access;

use Symfony\Component\HttpFoundation\Request;

/**
 * Compares the scopes of the request token with the scope a route requires.
 *
 * The site's token authentication sets the request attributes
 * `_evalgate_token_scopes` and `_evalgate_required_scope`.
 */
final class ScopeAccess {

  /**
   * Returns the scopes of the token, or NULL without a valid token.
   */
  public static function tokenScopes(Request $request): ?array {
    return $request->attributes->get('_evalgate_token_scopes');
  }

  /**
   * Returns 200, 401 without a token, or 403 when the scope is missing.
   */
  public function status(Request $request, string $required): int {
    $scopes = self::tokenScopes($request);
    if ($scopes === NULL) {
      return 401;
    }
    return in_array($required, $scopes, TRUE) ? 200 : 403;
  }

}
