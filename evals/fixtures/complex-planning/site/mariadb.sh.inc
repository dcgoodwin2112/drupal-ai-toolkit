# Only mariadb.sh supplies this account, scoped to one disposable schema.
read -r token
read -r secret
[[ "$token" =~ ^[a-f0-9]{32}$ && "$secret" =~ ^[a-f0-9]{40}$ ]] || exit 1
printf %s "$token" > nonce
db="fixture$token"
printf -v url 'mysql://fixture:%s@127.0.0.1:33306/%s' "$secret" "$db"
printf '[client]\nhost=127.0.0.1\nport=33306\nuser=fixture\npassword=%s\n' "$secret" > "$root/client.cnf"
sql() {
  mariadb --defaults-file="$root/client.cnf" -N -B "$db" "$@"
}
guard() {
  [[ "$db" == "fixture$token" && "$token" == "$(cat nonce)" && "$(sql -e "SELECT CONCAT(DATABASE(),':',nonce) FROM sentinel.identity_check")" == "$db:$token" ]]
}
snapshot() {
  guard snapshot || exit 1
  mariadb-dump --defaults-file="$root/client.cnf" --single-transaction --hex-blob \
    --skip-comments --order-by-primary --no-tablespaces "$db" > "$1.sql" || exit 1
}
load_snapshot() {
  guard restore && [[ -s "$1.sql" ]] || return 1
  sql -e "CREATE TABLE stale_restore (id INT);
    CREATE TRIGGER stale_trigger BEFORE INSERT ON stale_restore FOR EACH ROW SET NEW.id = 2;
    INSERT INTO stale_restore VALUES (1)" || return 1
  sql -e "DROP DATABASE $db; CREATE DATABASE $db" || return 1
  guard restore && sql < "$1.sql" || return 1
  snapshot restored
  cmp "$1.sql" restored.sql
}

guard || exit 1
# Exercise server identity independently of local name and marker checks.
if (sql() { printf '%s:wrong' "$db"; }; guard) ||
   (db=db; guard) || (printf invalid > nonce; guard); then
  echo 'Database isolation check failed' >&2
  exit 1
fi
printf %s "$token" > nonce
guard || exit 1

# Confirm limits on the actual disposable account before Drupal starts.
denied() {
  if sql -e "$1" >/dev/null 2> denied.log; then
    echo 'Unexpected privileges on fixture account' >&2
    exit 1
  fi
  grep -Eq '^ERROR (1044|1142) ' denied.log || { cat denied.log >&2; exit 1; }
}
denied "CREATE DATABASE outside$token"
denied 'UPDATE sentinel.identity_check SET nonce = nonce WHERE 0'
denied 'SELECT 1 FROM mysql.user LIMIT 0'
echo 'Scoped database access verified'
