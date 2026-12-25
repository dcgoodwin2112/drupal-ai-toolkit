<?php

namespace Drupal\badge;

/**
 * Builds a label that depends on the viewer's permissions.
 */
final class BadgeBuilder {

  /**
   * Builds the badge with its cache metadata.
   */
  public function build(string $label): array {
    return [
      '#plain_text' => $label,
      '#cache' => [
        'contexts' => ['user.permissions'],
        'tags' => ['config:badge.settings'],
      ],
    ];
  }

}
