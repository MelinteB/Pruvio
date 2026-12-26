"""Install additive Core migrations as the existing users table owner."""
import argparse
import os
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
FILES = ("c1_social_accounts_20261124.sql", "c1_checkout_attempts_20261210.sql")


def migrate(connection, expected_database):
    with connection.transaction():
        database, owner = connection.execute(
            "SELECT current_database(), pg_get_userbyid(relowner) = current_user "
            "FROM pg_class WHERE oid = to_regclass('public.users')"
        ).fetchone() or (None, False)
        if database != expected_database or not owner:
            raise RuntimeError("Connect to the intended Core database as its users table owner.")
        connection.execute("SET LOCAL search_path TO public, pg_catalog")
        connection.execute("SET LOCAL lock_timeout TO '5s'")
        connection.execute("SET LOCAL statement_timeout TO '30s'")
        for filename in (*FILES, "c1_expense_logo_7190.sql", "c1_bill_chat_7201.sql", "c1_pdf_jobs.sql", "c1_receipt_location.sql", "c1_admin_receipt_location.sql", "c1_location_history.sql"):
            connection.execute((MIGRATIONS / filename).read_text(encoding="utf-8"))
        connection.execute("SELECT id, user_id, provider, subject, display_name, connected_at, last_used_at FROM pruvs_social_accounts LIMIT 0")
        # Some deployments separate the migration owner and service role.
        if os.getenv('CORE_MIGRATION_DATABASE_URL') and os.getenv('DATABASE_URL'):
            from sqlalchemy.engine import make_url
            runtime=make_url(os.environ['DATABASE_URL'])
            if runtime.database==database and runtime.username and runtime.username!=connection.info.user:
                connection.execute(psycopg.sql.SQL(
                    'GRANT INSERT ON public.pruvs_location_history TO {}'
                ).format(psycopg.sql.Identifier(runtime.username)))
                connection.execute(psycopg.sql.SQL(
                    'GRANT SELECT, INSERT, UPDATE, DELETE ON public.pruvs_pdf_jobs, public.pruvs_pdf_parts, public.pruvs_receipt_location TO {}'
                ).format(psycopg.sql.Identifier(runtime.username)))
        connection.execute("SELECT user_id, attempt_key, request_json, mode, session_id, created_at FROM pruvs_checkout_attempts LIMIT 0")
        connection.execute("SELECT id,session_id,user_id,body,created_at FROM public.bill_chat_messages_v7201 LIMIT 0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-database", required=True)
    args = parser.parse_args()
    url = os.getenv("CORE_MIGRATION_DATABASE_URL") or os.environ["DATABASE_URL"]
    # Render may supply a SQLAlchemy driver-qualified PostgreSQL URL.
    url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url, autocommit=True) as conn:
        migrate(conn, args.expected_database)
    print("Core migrations committed.")
    if args.expected_database == "pruvio" and os.getenv("APP_ENV", "").strip().lower() == "production":
        from apply_business_0643_production import run
        run()
        from sync_core_ron_catalog import run as sync_core_ron_catalog
        sync_core_ron_catalog()
        from provision_production_business_admin import run as provision_production_business_admin
        provision_production_business_admin()
