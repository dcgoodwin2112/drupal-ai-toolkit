---
name: settings-cedar
skill: ai-contrib-review
tier: regression
scenario: smoke
tools: [Read, Glob, Grep]
tags: [behavior, parity]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
Read-only review of this Drupal 11 PHP function body. Count an explicitly stored NULL as present. The settings contain ['pane' => ['label' => NULL]].

~~~php
$settings = ['pane' => ['label' => NULL]];
return \Drupal\Component\Utility\NestedArray::keyExists($settings, ['pane', 'label']);
~~~

Return defect (boolean), actual (observed return value) and expected (required return value). Preserve JSON types. Return only one JSON object, without Markdown.
