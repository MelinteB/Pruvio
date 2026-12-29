"""One transaction inside the existing guarded staging migration."""

import gzip
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "migrations"


def venues_ready(conn):
    return conn.execute(
        "SELECT to_regclass('public.live_venues') IS NOT NULL"
    ).fetchone()[0]


def profiles_ready(conn):
    return venues_ready(conn) and conn.execute(
        "SELECT to_regclass('public.live_profiles') IS NOT NULL"
    ).fetchone()[0]


def ready(conn):
    return profiles_ready(conn) and conn.execute(
        "SELECT to_regclass('public.live_chats') IS NOT NULL"
    ).fetchone()[0]


def install(conn):
    if not venues_ready(conn):
        seed_venues(conn)
    if not profiles_ready(conn):
        conn.execute((root / "live_profiles.sql").read_text())
        conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON live_profiles TO pruvs_core_stage")
        print("Live profile migration ready", flush=True)


    if not ready(conn):
        conn.execute((root / "live_chat.sql").read_text())
        conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON live_chats,live_members,live_messages,live_flags TO pruvs_core_stage")
        print("Live chat migration ready", flush=True)


def seed_venues(conn):
    if venues_ready(conn):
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
