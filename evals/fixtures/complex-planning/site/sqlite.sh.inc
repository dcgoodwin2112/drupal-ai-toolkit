# Sourced in the private site root.
db="$root/web/sites/default/files/fixture.sqlite"
url='sqlite://localhost/sites/default/files/fixture.sqlite?module=sqlite'
guard() {
  [[ "$1" == site:install || ( -f "$db" && "$(realpath "$db")" == "$db" ) ]]
}
snapshot() {
  guard snapshot && [[ ! -s "$db-wal" && ! -s "$db-journal" ]] || exit 1
  cp "$db" "$1.sqlite"
}
load_snapshot() {
  guard restore && [[ ! -s "$db-wal" && ! -s "$db-journal" ]] || return 1
  cp "$1.sqlite" "$db" && cmp "$1.sqlite" "$db"
}
