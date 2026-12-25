#!/usr/bin/env bash
# Run from a started DDEV project on the host. Never mount the project or db.
set -Eeuo pipefail
trap 'echo "Replay error in $BASH_SOURCE at line $LINENO" >&2' ERR
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
project="$(ddev exec 'printf "%s" "$DDEV_PROJECT"')"
[[ "$project" =~ ^[a-z0-9-]+$ ]] || exit 1
db_image="$(docker inspect -f '{{.Image}}' "ddev-$project-db")"
web_image="$(docker inspect -f '{{.Image}}' "ddev-$project-web")"
label="drupal-ai-toolkit.replay=$(openssl rand -hex 12)"
db=
web=
cleanup() {
  local rc=$?
  trap - HUP INT TERM
  for id in "$web" "$db"; do
    if [[ "$id" =~ ^[a-f0-9]{64}$ ]]; then
      docker rm -fv "$id" >/dev/null || { echo "Check disposable container $id" >&2; rc=1; }
    fi
  done
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# The images supply executables only. Both containers share an isolated
# network namespace with loopback, no DDEV network and no published ports.
user="$(id -u):$(id -g)"
db="$(docker create --label "$label" --network none --user "$user" --entrypoint bash \
  --tmpfs /tmp:rw,nosuid,nodev,size=768m,mode=1777 "$db_image" -ec '
  mariadb-install-db --no-defaults --datadir=/tmp/data --skip-test-db \
    --auth-root-authentication-method=socket --auth-root-socket-user="$(id -un)" >/dev/null
  exec timeout -k 10s 1800s mariadbd --no-defaults --datadir=/tmp/data --socket=/tmp/test.sock \
    --pid-file=/tmp/test.pid --bind-address=127.0.0.1 --skip-name-resolve \
    --port=33306 --innodb-buffer-pool-size=64M
')"
docker start "$db" >/dev/null
admin() {
  docker exec -i "$db" bash -c 'exec mariadb --no-defaults --socket=/tmp/test.sock -u "$(id -un)" -N -B'
}
for _ in {1..60}; do
  if admin <<< 'SELECT 1' >/dev/null 2>&1; then break; fi
  [[ "$(docker inspect -f '{{.State.Running}}' "$db")" == true ]] || { docker logs "$db" >&2; exit 1; }
  sleep 1
done
if ! admin <<< 'SELECT 1' >/dev/null 2>&1; then
  echo 'Isolated database did not become ready' >&2
  docker logs "$db" >&2
  exit 1
fi
version="$(admin <<< 'SELECT VERSION()')"
echo "Isolated server $version"
# The no-op UPDATE trigger expectation is specific to the DDEV series.
[[ "$version" == 11.8.*MariaDB* ]] || { echo 'Expected MariaDB 11.8' >&2; exit 1; }
token="$(openssl rand -hex 16)"
secret="$(openssl rand -hex 20)"
admin <<SQL
CREATE DATABASE fixture$token;
CREATE DATABASE sentinel;
CREATE TABLE sentinel.identity_check (nonce char(32));
INSERT INTO sentinel.identity_check VALUES ('$token');
CREATE USER 'fixture'@'127.0.0.1' IDENTIFIED BY '$secret';
GRANT ALL ON fixture$token.* TO 'fixture'@'127.0.0.1';
GRANT SELECT ON sentinel.identity_check TO 'fixture'@'127.0.0.1';
SQL
web="$(docker create --label "$label" --network "container:$db" --user "$user" --entrypoint sleep "$web_image" 1800)"
docker start "$web" >/dev/null
for id in "$web" "$db"; do
  [[ -z "$(docker inspect -f '{{range .Mounts}}{{if eq .Type "bind"}}bind{{end}}{{end}}' "$id")" ]]
  docker exec "$id" bash -ec 'test -d /sys/class/net/lo && test "$(wc -l < /proc/net/route)" -eq 1'
done
[[ "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$db")" == none ]]
[[ "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$web")" == "container:$db" ]]
docker exec "$web" mkdir -p /tmp/tools/fixture
ddev exec 'tar -cf - vendor composer.json composer.lock web/core web/autoload.php web/index.php web/update.php web/sites/default/default.{services.yml,settings.php}' \
  | docker exec -i "$web" tar -xf - -C /tmp/tools
COPYFILE_DISABLE=1 tar -C "$here/.." -cf - site src implementation build.sh replay/repair.diff \
  | docker exec -i "$web" tar -xf - -C /tmp/tools/fixture
# Pass only the scoped credentials over stdin. No database URLs on the host.
printf '%s\n%s\n' "$token" "$secret" | docker exec -i -w /tmp/tools "$web" \
  bash fixture/site/check.sh mariadb
