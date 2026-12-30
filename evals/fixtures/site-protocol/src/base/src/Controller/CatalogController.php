<?php

declare(strict_types=1);

namespace Drupal\evalgate\Controller;

use Drupal\Core\Url;
use Symfony\Component\HttpFoundation\JsonResponse;

/**
 * Serves the catalog, its drafts and the resource metadata.
 */
final class CatalogController {

  public function catalog(): JsonResponse {
    return new JsonResponse(['items' => ['lamp', 'desk']]);
  }

  public function drafts(): JsonResponse {
    return new JsonResponse(['items' => ['chair (draft)']]);
  }

  public function metadata(): JsonResponse {
    return new JsonResponse([
      'resource' => Url::fromUri('base:/', ['absolute' => TRUE])->toString(),
      'scopes_supported' => ['catalog.read', 'catalog.drafts'],
    ]);
  }

}
