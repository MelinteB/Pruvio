"""Install missing additive Core checkout and expense logo schema before combined staging starts.

No production URL is accepted. Never run from an HTTP request or ASGI lifespan.
An optional temporary staging Core owner credential can be used when the
application role has no DDL permission; do not reuse Business credentials.
"""
import os
from pathlib import Path
from sqlalchemy.engine import make_url
import psycopg
from psycopg import sql

DATABASE = "pruvs_core_staging"
APP_ROLE = "pruvs_core_stage"
HOST = "dpg-dacoe2rm8hqs73binaq0-a"
TABLE = "public.pruvs_checkout_attempts"
DDL = Path(__file__).resolve().parents[1] / "migrations" / "c1_checkout_attempts_20261210.sql"


LOGO_DDL = Path(__file__).resolve().parents[1] / "migrations" / "c1_expense_logo_7190.sql"
CHAT_DDL = Path(__file__).resolve().parents[1] / "migrations" / "c1_bill_chat_7201.sql"
CHAT_TABLE = 'public.bill_chat_messages_v7201'


def chat_ready(conn):
    return conn.execute('SELECT to_regclass(%s) IS NOT NULL',(CHAT_TABLE,)).fetchone()[0]


def verify_chat(conn):
    conn.execute('SELECT id,session_id,user_id,body,created_at FROM public.bill_chat_messages_v7201 LIMIT 0')
    if not conn.execute("SELECT has_table_privilege(current_user,%s,'SELECT') AND has_table_privilege(current_user,%s,'INSERT') AND has_sequence_privilege(current_user,pg_get_serial_sequence(%s,'id'),'USAGE')",(CHAT_TABLE,CHAT_TABLE,CHAT_TABLE)).fetchone()[0]:
        raise RuntimeError('Core staging chat permissions missing')



def logo_ready(conn):
    column = conn.execute(
        "SELECT data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='pruvs_expense_companies' "
        "AND column_name='logo_data'"
    ).fetchone()
    if column is None:
        return False
    if tuple(column) != ("text", "YES"):
        raise RuntimeError("Core staging expense company logo column has incompatible definition")
    return True


def verify_logo(conn):
    if not logo_ready(conn):
        raise RuntimeError("Core staging expense company logo column is missing")
    conn.execute("SELECT logo_data FROM public.pruvs_expense_companies LIMIT 0")
    for privilege in ("SELECT", "INSERT", "UPDATE"):
        if not conn.execute(
            "SELECT has_column_privilege(current_user, 'public.pruvs_expense_companies', 'logo_data', %s)",
            (privilege,)
        ).fetchone()[0]:
            raise RuntimeError("Core staging expense company logo column is missing application grants")


def checked_url(raw, app=False):
    url = make_url(raw.strip())
    if (url.drivername not in ("postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg2")
            or url.database != DATABASE or not url.host
            or url.host.split(".")[0] != HOST or not url.username
            or (app and url.username != APP_ROLE)):
        raise RuntimeError("Refusing Core staging migration: unexpected database, server or role")
    return url.set(drivername="postgresql")


def connect(url):
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True, connect_timeout=10, options='-c lock_timeout=5000 -c statement_timeout=30000')


def identity(conn):
    return conn.execute("SELECT current_database(), current_user, inet_server_addr()::text, inet_server_port()").fetchone()


def verify(conn):
    conn.execute("SELECT user_id, attempt_key, request_json, mode, session_id, created_at FROM public.pruvs_checkout_attempts LIMIT 0")
    columns = dict(conn.execute(
        "SELECT column_name, is_nullable FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='pruvs_checkout_attempts'"
    ).fetchall())
    if any(columns.get(name) != "NO" for name in ("user_id", "attempt_key", "request_json", "mode", "created_at")):
        raise RuntimeError("Core staging checkout table has incompatible nullability")
    constraints = conn.execute(
        "SELECT contype, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid=to_regclass(%s)", (TABLE,)
    ).fetchall()
    if not all(any(kind == expected and fragment in definition for kind, definition in constraints)
               for expected, fragment in (("p", "PRIMARY KEY (user_id)"),
                   ("u", "UNIQUE (attempt_key)"), ("f", "REFERENCES users(id) ON DELETE CASCADE"))):
        # PostgreSQL may schema-qualify the referenced table depending on search_path.
        normalized = [(kind, definition.replace("public.users", "users")) for kind, definition in constraints]
        if not all(any(kind == expected and fragment in definition for kind, definition in normalized)
                   for expected, fragment in (("p", "PRIMARY KEY (user_id)"),
                       ("u", "UNIQUE (attempt_key)"), ("f", "REFERENCES users(id) ON DELETE CASCADE"))):
            raise RuntimeError("Core staging checkout table has incompatible constraints")
    if not conn.execute("SELECT has_table_privilege(current_user, %s, 'SELECT,INSERT,UPDATE,DELETE')", (TABLE,)).fetchone()[0]:
        raise RuntimeError("Core staging checkout table is missing application grants")


RECEIPT_TABLES = ('pruvs_pdf_jobs', 'pruvs_pdf_parts', 'pruvs_receipt_location')
RECEIPT_FILES = ('c1_pdf_jobs.sql', 'c1_receipt_location.sql',
                 'c1_admin_receipt_location.sql', 'c1_location_history.sql')


def receipts_ready(conn):
    for name in (*RECEIPT_TABLES, 'pruvs_location_history'):
        table = 'public.' + name
        if not conn.execute('SELECT to_regclass(%s) IS NOT NULL', (table,)).fetchone()[0]:
            return False
        rights = ('INSERT',) if name == 'pruvs_location_history' else ('SELECT','INSERT','UPDATE','DELETE')
        for right in rights:
            if not conn.execute('SELECT has_table_privilege(%s,%s,%s)', (APP_ROLE,table,right)).fetchone()[0]:
                return False
    return conn.execute(
        "SELECT EXISTS(SELECT 1 FROM pg_constraint WHERE conrelid=to_regclass('public.pruvs_receipt_location') "
        "AND conname='receipt_location_source_v2' AND convalidated)"
    ).fetchone()[0]


def migrate_receipts(conn, owner):
    if receipts_ready(conn):
        return
    for filename in RECEIPT_FILES:
        conn.execute((DDL.parent / filename).read_text(encoding='utf-8'))
    if owner != APP_ROLE:
        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON public.pruvs_pdf_jobs, "
            "public.pruvs_pdf_parts, public.pruvs_receipt_location TO {}").format(sql.Identifier(APP_ROLE)))
        conn.execute(sql.SQL("GRANT INSERT ON public.pruvs_location_history TO {}").format(sql.Identifier(APP_ROLE)))
    if not receipts_ready(conn):
        raise RuntimeError('Staging receipt schema or permissions incomplete')


def run():
    if (os.getenv("PRUVS_PLATFORM_COMBINED_STAGING", "").strip().lower() != "true"
            or os.getenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "").strip().lower() == "true"):
        raise RuntimeError("Refusing Core migration outside combined staging")
    app_url = checked_url(os.environ["DATABASE_URL"], app=True)
    import live_seed
    owner_raw = os.getenv("PRUVS_STAGING_CORE_MIGRATION_DATABASE_URL", "").strip()
    with connect(app_url) as app_conn:
        app_id = identity(app_conn)
        if app_id[:2] != (DATABASE, APP_ROLE):
            raise RuntimeError("Unexpected Core staging connection identity")
        checkout_exists = app_conn.execute("SELECT to_regclass(%s) IS NOT NULL", (TABLE,)).fetchone()[0]
        if checkout_exists:
            verify(app_conn)
            print("Core staging checkout attempts schema already verified.", flush=True)
        if live_seed.ready(app_conn) and checkout_exists and logo_ready(app_conn) and chat_ready(app_conn) and receipts_ready(app_conn):
            verify_logo(app_conn)
            verify_chat(app_conn)
            print("Core staging bill chat schema already verified.", flush=True)
            print("Core staging expense company logo schema already verified.", flush=True)
            return
        owner_url = checked_url(owner_raw) if owner_raw else app_url
        if (owner_url.host.lower(), owner_url.port or 5432) != (app_url.host.lower(), app_url.port or 5432):
            raise RuntimeError("Core staging migration credential points to a different server")
        with connect(owner_url) as conn:
            owner_id = identity(conn)
            if owner_id[0] != DATABASE or owner_id[2:] != app_id[2:]:
                raise RuntimeError("Core staging migration connection identity mismatch")
            with conn.transaction():
                conn.execute("SET LOCAL search_path TO public, pg_catalog")
                conn.execute("SET LOCAL lock_timeout TO '5s'")
                conn.execute("SET LOCAL statement_timeout TO '30s'")
                if not conn.execute("SELECT pg_try_advisory_xact_lock(76114621, 7183)").fetchone()[0]:
                    raise RuntimeError("Another Core staging migration is running")
                migrate_receipts(conn, owner_id[1])
                live_seed.install(conn)
                if not checkout_exists:
                    allowed = conn.execute(
                        "SELECT has_schema_privilege(current_user, 'public', 'CREATE') AND "
                        "has_table_privilege(current_user, 'public.users', 'REFERENCES')"
                    ).fetchone()[0]
                    if not allowed:
                        raise RuntimeError("Core staging checkout migration requires a temporary staging-only owner credential: PRUVS_STAGING_CORE_MIGRATION_DATABASE_URL")
                    conn.execute(DDL.read_text(encoding="utf-8"))
                    if owner_id[1] != APP_ROLE:
                        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.pruvs_checkout_attempts TO {}").format(sql.Identifier(APP_ROLE)))
                if not logo_ready(conn):
                    ownership = conn.execute(
                        "SELECT pg_has_role(current_user, c.relowner, 'USAGE') "
                        "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                        "WHERE n.nspname='public' AND c.relname='pruvs_expense_companies'"
                    ).fetchone()
                    if ownership is None:
                        raise RuntimeError("Core staging expense company table is missing")
                    if not ownership[0]:
                        raise RuntimeError("Core staging expense logo migration requires a temporary staging-only owner credential: PRUVS_STAGING_CORE_MIGRATION_DATABASE_URL")
                    try:
                        conn.execute(LOGO_DDL.read_text(encoding="utf-8"))
                    except psycopg.errors.InsufficientPrivilege:
                        raise RuntimeError("Core staging expense logo migration requires a temporary staging-only owner credential: PRUVS_STAGING_CORE_MIGRATION_DATABASE_URL") from None
                if not chat_ready(conn):
                    try:
                        conn.execute(CHAT_DDL.read_text(encoding='utf-8'))
                    except psycopg.errors.InsufficientPrivilege:
                        raise RuntimeError('Core staging chat migration requires a temporary staging-only owner credential: PRUVS_STAGING_CORE_MIGRATION_DATABASE_URL') from None
                    if owner_id[1] != APP_ROLE:
                        conn.execute(sql.SQL('GRANT SELECT, INSERT ON TABLE public.bill_chat_messages_v7201 TO {}').format(sql.Identifier(APP_ROLE)))
                        conn.execute(sql.SQL('GRANT USAGE, SELECT ON SEQUENCE public.bill_chat_messages_v7201_id_seq TO {}').format(sql.Identifier(APP_ROLE)))
        verify(app_conn)
        verify_logo(app_conn)
        verify_chat(app_conn)
        if not receipts_ready(app_conn):
            raise RuntimeError('Core staging receipt migration did not complete')
    print("Core staging checkout attempts migration applied and verified.", flush=True)
    print("Core staging expense company logo migration applied and verified.", flush=True)
    print("Core staging bill chat migration applied and verified.", flush=True)


if __name__ == "__main__":
    run()
