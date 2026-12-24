#!/usr/bin/env bash
# Run from the toolkit. Copy to $DATA/contributions/issues/<iid>/scripts/ and edit the endpoint.
# Run bash request.sh login after a restore, then bash request.sh <label>.
# Keep real request values in evidence/local/request.json. Only print HTTP status.
set -euo pipefail
umask 077
script_dir=$(cd "$(dirname "$0")" && pwd -P)
project=$(git rev-parse --show-toplevel)
iid=$(basename "$(dirname "$script_dir")")
cd "$project"
data=$(python3 scripts/contrib/data_dir.py)
[[ "$script_dir" == "$data/contributions/issues/$iid/scripts" ]] || exit 2
local_dir=$(python3 scripts/contrib/evidence.py local "$iid")
label=${1:?supply login or a short label}
[[ $label =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$ ]] || exit 2
out=$(mktemp -d "$local_dir/$label.XXXXXXXX")
exec 2>"$out/errors.log"
BASE=${BASE:-http://127.0.0.1:60942}
cookie="$local_dir/session.cookies"

if [[ $label == login ]]; then
  link=$(ddev drush uli --uid="${UID_:-1}" --uri="$BASE" --no-browser | tail -1)
  curl -qsS -o /dev/null -c "$out/cookies" -L "$link"
  grep -q SESS "$out/cookies" || { echo 'Login failed' ; exit 1; }
  [[ ! -L $cookie && ! -d $cookie ]] || exit 1
  mv "$out/cookies" "$cookie"
  echo 'Login succeeded'
  exit 0
fi

[[ -f $cookie && ! -L $cookie ]] || { echo 'Run login first'; exit 1; }
since=$(date +%s)
# Match the real request's method, headers and shape. Use synthetic values by default.
payload="$local_dir/request.json"
if [[ ! -f $payload ]]; then
  payload="$out/request.json"
  printf '%s\n' '{"prompt":"Write two short sentences."}' > "$payload"
fi
[[ ! -L $payload ]] || exit 1
code=$(curl -qsS -o "$out/response.body" -w '%{http_code}' -b "$cookie" \
  -H 'Content-Type: application/json' --data-binary "@$payload" "$BASE/api/<endpoint>")
printf 'HTTP %s\n' "$code"
ddev drush ev "
\$db = \Drupal::database();
foreach (\$db->select('watchdog','w')->fields('w',['message','variables'])->condition('type','ai_context')->condition('timestamp',$since,'>=')->orderBy('wid')->execute()->fetchAll() as \$r) { \$v = unserialize(\$r->variables) ?: []; echo '  log: ', strtr(\$r->message, \$v), PHP_EOL; }
\$st = \Drupal::entityTypeManager()->getStorage('ai_context_usage');
foreach (\$st->loadMultiple(\$st->getQuery()->accessCheck(FALSE)->condition('created',$since,'>=')->execute()) as \$u) { echo '  usage: item=', \$u->get('context_item_id')->target_id, ' consumer=', \$u->get('consumer_id')->value, ' entity=', \$u->get('entity_item_type')->value, ':', \$u->get('entity_item_id')->value, PHP_EOL; }
" > "$out/drupal.log"
