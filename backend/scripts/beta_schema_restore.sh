#!/usr/bin/env bash
# Synthetic PostgreSQL rehearsal. Never connects to a configured service.
set -euo pipefail
unset PGHOST PGPORT PGUSER PGDATABASE PGSERVICE PGPASSWORD PGOPTIONS
tmp=$(mktemp -d)
export PATH="$(pg_config --bindir):$PATH"
export PGHOST="$tmp" PGUSER="$(id -un)" PGDATABASE=postgres
trap 'pg_ctl -D "$tmp/db" -m fast stop >/dev/null || true; rm -rf -- "$tmp"' EXIT
initdb -D "$tmp/db" -A trust >/dev/null
pg_ctl -D "$tmp/db" -l "$tmp/log" -o "-c listen_addresses='' -k $tmp" start
createdb rehearsal
python -m scripts.beta_schema_restore
