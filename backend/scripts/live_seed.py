"""One transaction inside the existing guarded staging migration."""

import gzip
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "migrations"


def ready(conn):
    return conn.execute(
        "SELECT to_regclass('public.live_venues') IS NOT NULL"
    ).fetchone()[0]


def install(conn):
    if ready(conn):
        return
    with gzip.open(root / "live-ro.json.gz", "rt", encoding="utf8") as f:
        rows = json.load(f)
    if len(rows) != 12410:
        raise RuntimeError("Unexpected Live seed")
    conn.execute((root / "live.sql").read_text())
    with conn.cursor().copy(
        "COPY live_venues(id,name,city,lat,lon,categories,status,address,notes) FROM STDIN"
    ) as stream:
        for key, row in rows.items():
            stream.write_row((key, *row))
    conn.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON live_venues,live_actions,live_presence TO pruvs_core_stage"
    )
    print("Live Romania seed imported:", len(rows), flush=True)
