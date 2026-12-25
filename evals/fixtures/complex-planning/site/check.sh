#!/usr/bin/env bash
# Run with ddev exec bash evals/fixtures/complex-planning/site/check.sh.
set -Eeuo pipefail
trap 'echo "Replay error in $BASH_SOURCE at line $LINENO" >&2' ERR
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
backend=sqlite
if (( $# )); then
  [[ $# == 1 && "$1" == mariadb && -d /sys/class/net/lo && "$(wc -l < /proc/net/route)" -eq 1 ]] || exit 1
  backend=mariadb
elif [[ -z "${DDEV_PROJECT:-}" ]]; then
  exit 1
fi
[[ -x vendor/bin/drush && -d web/core ]] || exit 1
root="$(mktemp -d /tmp/drupal-plans.XXXXXXXX)"
[[ "$root" =~ ^/tmp/drupal-plans\.[a-zA-Z0-9]{8}$ ]] || exit 1
cleanup() {
  chmod -R u+w "$root"
  rm -rf -- "$root"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mkdir -p "$root"/{home,sync,web/{modules/custom,themes,profiles,sites/default/files}}
cp -R vendor composer.json composer.lock "$root/"
cp -R web/core web/autoload.php web/index.php web/update.php "$root/web/"
cp web/sites/default/{default.services.yml,default.settings.php} "$root/web/sites/default/"
cp "$here/probe.php" "$root/"
cd "$root"
# No project settings, existing database, Drush aliases or local package links.
[[ -z "$(find web vendor -type l -print -quit)" ]] || exit 1
modules="$root/web/modules/custom"
source "$here/$backend.sh.inc"
dr() {
  [[ "$PWD" == "$root" && "$(realpath web)" == "$root/web" ]] || exit 1
  [[ "$(realpath "$modules")" == "$modules" && "$(realpath sync)" == "$root/sync" ]] || exit 1
  guard "$1" || exit 1
  env -i HOME="$root/home" PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 \
    "$root/vendor/bin/drush" --root="$root/web" --uri=http://localhost "$@"
}
probe() {
  dr php:eval "require '$root/probe.php'; $1"
}
dr site:install minimal --db-url="$url" -y -q
chmod u+w web/sites/default/settings.php
echo "\$settings['config_sync_directory'] = '$root/sync';" >> web/sites/default/settings.php
probe 'identity();'
dr en language -y -q
probe 'language_and_counters();'

# Snapshot only between completed Drush calls. Restore at the exact same path.
restore() {
  load_snapshot "$1" || exit 1
  dr cr -q
  probe 'identity();'
}
snapshot clean
cp -R "$here/../src/"{directory_map,digest} "$modules/"
# Install the previous release, before the new hook and schema exist.
digest="$modules/digest"
printf '<?php\nfunction digest_update_11000(): void {}\n' > "$digest/digest.install"
sed -i 's/interval/period/g' "$digest"/config/{schema/digest.schema,install/digest.settings}.yml
dr en directory_map digest -y -q
probe 'legacy();'
dr cex -y -q >/dev/null
snapshot legacy
cp -R "$here/../src/digest/." "$digest/"

pending() {
  dr updatedb:status --format=json > pending.json
  if [[ "$1" == yes ]]; then
    php -r '
      $rows = json_decode(file_get_contents("pending.json"), TRUE, 512, JSON_THROW_ON_ERROR);
      $row = array_values($rows)[0] ?? [];
      exit(count($rows) === 1 && ($row["module"] ?? "") === "digest"
        && (string) ($row["update_id"] ?? "") === "11001" ? 0 : 1);'
  else
    [[ ! -s pending.json ]] || grep -Eq '^[[:space:]]*(\[\]|\{\})[[:space:]]*$' pending.json
  fi
}
upgrade() {
  local scenario=$1 outcome=$2
  restore legacy
  probe "seed_digest('$scenario');"
  if [[ "$scenario" == import ]]; then
    dr cex -y -q >/dev/null
    probe 'import_interval();'
    dr cim -y -q
    probe 'check_import_first();'
  fi
  pending yes
  if [[ "$scenario" == zero ]]; then
    probe 'interrupt_update();'
    if dr updb -y > fault.log 2>&1; then
      echo "Expected the injected update fault" >&2
      exit 1
    fi
    grep -q 'fixture_interrupt' fault.log || { tail -15 fault.log >&2; exit 1; }
    probe 'resume_update();'
    pending yes
    echo 'Interrupted zero update preserved legacy data and remained pending'
  fi
  dr updb -y -q
  pending no
  probe "verify_digest('$scenario', '$outcome');"
  dr updb -y -q
  probe "verify_digest('$scenario', '$outcome');"
  echo "digest $scenario ($outcome) verified"
}

# Fault controls must reach the named wrong states.
restore legacy
dr cex -y -q >/dev/null
probe 'seed_map(); inspect_map(FALSE);'
dr cim -y -q
probe 'check_map(FALSE);'
echo 'directory_map seeded defect reproduced'
upgrade zero broken
upgrade mixed broken
upgrade import broken

git -C "$modules" apply --no-index --include='directory_map/*' --include='digest/*' "$here/../replay/repair.diff"
restore legacy
dr cex -y -q >/dev/null
probe 'seed_map(); inspect_map(TRUE);'
dr cim -y -q
probe 'check_map(TRUE);'
dr cim -y > repeat.log 2>&1
grep -q 'There are no changes to import' repeat.log
probe 'check_map(TRUE); malformed_map();'
dr cim -y -q
probe 'check_malformed_import(2);'
dr cim -y > malformed-repeat.log 2>&1
grep -q 'directory_map.settings' malformed-repeat.log
probe 'check_malformed_import(3);'
echo 'directory_map valid convergence, French override and repeated malformed import verified'

for scenario in zero mixed import normal; do
  upgrade "$scenario" fixed
done
restore clean
dr en digest -y -q
pending no
probe 'fresh();'
dr updb -y -q
probe 'fresh();'
echo 'digest fresh install verified'

# Replay the reviewed synthetic fix in a bootstrapped site at both revisions.
bash "$here/../implementation/build.sh" "$root/work"
repo="$root/work/candidate"
mkdir "$modules/relay"
git -C "$repo" archive mr | tar -xf - -C "$modules/relay"
dr en relay -y -q
probe 'delivery([30, 301, -1]);'
git -C "$repo" archive HEAD | tar -xf - -C "$modules/relay"
dr cr -q
probe 'delivery([0, 300, 30]);'
echo 'Relay MR and corrected revision verified in Drupal'
