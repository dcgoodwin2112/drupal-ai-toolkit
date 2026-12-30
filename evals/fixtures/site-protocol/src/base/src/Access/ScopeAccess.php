<?php

declare(strict_types=1);

namespace Drupal\evalgate\Access;

use Drupal\Core\Access\AccessResult;
use Drupal\Core\Access\AccessResultInterface;
use Drupal\Core\Routing\Access\AccessInterface;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\Routing\Route;

/**
 * Compares the scopes of the request token with the scope a route requires.
 *
 * The site's token authentication sets the request attributes
 * `_evalgate_token_scopes` and `_evalgate_required_scope`.
 */
final class ScopeAccess implements AccessInterface {

  /**
   * Returns the scopes of the token, or NULL without a valid token.
   *
   * Without a valid token, the authentication provider answers with a 401.
   */
  public static function tokenScopes(Request $request): ?array {
    return $request->attributes->get('_evalgate_token_scopes');
  }

  /**
   * Allows the request when its token has the scope that the route requires.
   */
  public function access(Route $route, Request $request): AccessResultInterface {
    $required = $route->getRequirement('_evalgate_scope');
    return AccessResult::allowedIf(in_array($required, self::tokenScopes($request) ?? [], TRUE))->setCacheMaxAge(0);
  }

}
