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
psql -X -v ON_ERROR_STOP=1 rehearsal <<'SQL'
CREATE TABLE receipts(id bigserial PRIMARY KEY, total_bani integer NOT NULL CHECK(total_bani>0));
CREATE TABLE allocations(receipt_id bigint REFERENCES receipts(id), person integer, amount integer NOT NULL, PRIMARY KEY(receipt_id,person));
CREATE TABLE invoices(event_id text PRIMARY KEY, receipt_id bigint REFERENCES receipts(id));
SQL
cat > "$tmp/mix.sql" <<'SQL'
BEGIN;
INSERT INTO receipts(total_bani) VALUES (52117) RETURNING id AS rid \gset
INSERT INTO allocations VALUES (:rid,1,25237),(:rid,2,26880);
INSERT INTO invoices VALUES ('evt_' || :rid, :rid) ON CONFLICT DO NOTHING;
INSERT INTO invoices VALUES ('evt_' || :rid, :rid) ON CONFLICT DO NOTHING;
SELECT total_bani FROM receipts WHERE id=:rid;
COMMIT;
SQL
pgbench -n -c 8 -j 2 -t 125 -f "$tmp/mix.sql" rehearsal
python -u -m scripts.beta_hour 3600
pg_dump --format=custom --file="$tmp/snapshot" rehearsal
createdb restored
pg_restore --exit-on-error --single-transaction -d restored "$tmp/snapshot"
for db in rehearsal restored; do
  test "$(psql -XAt -v ON_ERROR_STOP=1 "$db" -c 'SELECT count(*) FROM receipts r JOIN invoices i ON i.receipt_id=r.id AND i.event_id=concat($$evt_$$,r.id) WHERE r.total_bani=(SELECT sum(amount) FROM allocations a WHERE a.receipt_id=r.id)')" = 1000
  for table in receipts invoices allocations scans; do
    psql -XAt -v ON_ERROR_STOP=1 "$db" -c "SELECT * FROM $table ORDER BY 1,2" | sha256sum
  done > "$tmp/$db"
done
diff "$tmp/rehearsal" "$tmp/restored"
test "$(psql -XAtq -v ON_ERROR_STOP=1 restored -c 'INSERT INTO receipts(total_bani) VALUES (1) RETURNING id')" = 1001
echo 'Synthetic restore passed with 1000 reconciled receipts and duplicate events suppressed'
