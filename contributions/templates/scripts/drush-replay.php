<?php

/**
 * @file
 * Template: replay a consumer request at the service level under drush.
 *
 * Copy to $DATA/contributions/issues/<iid>/scripts/, edit the ENDPOINT, PAYLOAD,
 * and the dispatch block, then:
 *   # From the toolkit, stream the script without its PHP opening tag.
 *   sed '1d' "$DATA/contributions/issues/<iid>/scripts/<name>.php" | ddev drush php:script - -- [referer] [tokens-json]
 *
 * Keeps the two things every ad-hoc replay forgot at least once:
 * 1. drush runs anonymous — the selector's access-checked load drops every
 *    item unless we switch to uid 1 (or the user under test);
 * 2. the request must be on the request stack before any resolver call, and
 *    the resolver's memoized entity must be cleared between runs.
 */

use Symfony\Component\HttpFoundation\Request;

const ENDPOINT = 'http://127.0.0.1:60942/api/<proxy-endpoint>';
const MARKERS = ['PIRATE', 'SECTION', 'TERM'];

$args = $extra ?? [];
$referer = $args[0] ?? '';
$tokens = isset($args[1]) ? (json_decode($args[1], TRUE) ?: []) : [];

$server = ['CONTENT_TYPE' => 'application/json'];
if ($referer !== '') {
  $server['HTTP_REFERER'] = $referer;
}
$payload = ['prompt' => 'hi'];
$request = Request::create(ENDPOINT, 'POST', [], [], [], $server, json_encode($payload));
\Drupal::requestStack()->push($request);
$switcher = \Drupal::service('account_switcher');
$switcher->switchTo(\Drupal::entityTypeManager()->getStorage('user')->load(1));
\Drupal::service('ai_context.request_info_resolver')->clearEntity();

// --- Dispatch: replace with the event or service call under review. ------
$prompt = '';
// Example (agent path):
// $event = new \Drupal\ai_agents\Event\BuildSystemPromptEvent('Base prompt.', '<agent id>', $tokens);
// \Drupal::service('event_dispatcher')->dispatch($event, \Drupal\ai_agents\Event\BuildSystemPromptEvent::EVENT_NAME);
// $prompt = $event->getSystemPrompt();

// --- Report. ---------------------------------------------------------------
printf("sha=%s has_referer=%d token_count=%d\n",
  trim((string) shell_exec('git -C /var/www/html/web/modules/contrib/<module> rev-parse --short HEAD')),
  $referer !== '', count($tokens));
foreach (MARKERS as $m) {
  printf("  [[%s]] %s\n", $m, str_contains($prompt, "[[$m]]") ? 'PRESENT' : 'absent');
}
printf("  prompt_len=%d\n", strlen($prompt));

$switcher->switchBack();
\Drupal::requestStack()->pop();
