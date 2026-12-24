<?php

/**
 * @file
 * Seed preconditions for a context-scope review (invariants.md "Seeded scope fixtures").
 *   ddev drush php:script contributions/templates/scripts/seed-check.php -- entity_type site_section taxonomy entity_item [consumer_id …]
 * Prints one line per scope: the storage it reads, whether it exists here, and the
 * scope setting state; then the workflow applied to ai_context_item and the consumer
 * rows for any `type:instance` ids given. Read-only.
 */

$args = $extra ?? [];
$ml = \Drupal::moduleHandler();
$etm = \Drupal::entityTypeManager();
$out = static fn(string $m) => print($m . PHP_EOL);

$needs = [
  'entity_item' => ['module' => 'dynamic_entity_reference', 'field' => 'entity_items'],
  'taxonomy' => ['module' => 'taxonomy', 'field' => NULL],
  'entity_type' => ['module' => NULL, 'field' => NULL],
  'site_section' => ['module' => NULL, 'field' => NULL],
  'language' => ['module' => 'language', 'field' => NULL],
  'roles' => ['module' => NULL, 'field' => NULL],
];
$item_fields = \Drupal::service('entity_field.manager')->getFieldStorageDefinitions('ai_context_item');
$scopes = array_values(array_filter($args, static fn($a) => !str_contains($a, ':')));
$consumers = array_values(array_filter($args, static fn($a) => str_contains($a, ':')));

foreach ($scopes ?: array_keys($needs) as $scope) {
  $n = $needs[$scope] ?? ['module' => NULL, 'field' => NULL];
  $module_ok = $n['module'] === NULL || $ml->moduleExists($n['module']);
  $field_ok = $n['field'] === NULL || isset($item_fields[$n['field']]);
  $enabled = \Drupal::config("ai_context.scope_settings.$scope")->get('enabled');
  $out(sprintf('scope %-13s module=%-24s field=%-13s enabled=%s -> %s',
    $scope,
    ($n['module'] ?? '-') . ($n['module'] ? ($module_ok ? ' ok' : ' MISSING') : ''),
    ($n['field'] ?? '-') . ($n['field'] ? ($field_ok ? ' ok' : ' MISSING') : ''),
    var_export($enabled, TRUE),
    ($module_ok && $field_ok) ? 'seedable' : 'NOT COVERED (storage missing)'));
}

$wf = 'none';
if ($ml->moduleExists('content_moderation')) {
  foreach ($etm->getStorage('workflow')->loadMultiple() as $w) {
    $types = $w->getTypePlugin()->getConfiguration()['entity_types'] ?? [];
    if (isset($types['ai_context_item'])) {
      $wf = $w->id() . ' (items created by code must set moderation_state=published)';
    }
  }
}
$out("workflow on ai_context_item: $wf");

$rows = \Drupal::config('ai_context.consumers')->get('consumers') ?? [];
foreach ($consumers as $cid) {
  $row = current(array_filter($rows, static fn($r) => ($r['consumer_id'] ?? '') === $cid)) ?: NULL;
  [$type] = explode(':', $cid, 2);
  $type_enabled = \Drupal::config("ai_context.consumer_type_settings.$type")->get('enabled');
  $out(sprintf('consumer %-36s row=%s push=%s mode=%s type_enabled=%s',
    $cid, $row ? 'present' : 'ABSENT',
    $row ? var_export((bool) ($row['push_enabled'] ?? FALSE), TRUE) : '-',
    $row ? ($row['selection_mode'] ?? '-') : '-',
    $type_enabled === NULL ? 'default(true)' : var_export((bool) $type_enabled, TRUE)));
}
