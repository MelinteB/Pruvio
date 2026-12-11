"""Guarded additive production Business migrations for 0.6.43.

Only the reviewed Business SQL files b13–b21 are accepted. Run before the
production application is switched over. No staging credentials or data.
"""
import os
import re
from pathlib import Path
import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

MIGRATIONS = (
    ("b13a0623_merchant_accounts.sql", ("merchant_signup_rates", "merchant_staff_actions_v1")),
    ("b14a0624_campaign_gallery.sql", ("loyalty_promotion_gallery_v0624",)),
    ("b15a0624_management.sql", ("merchant_location_archives_v0624", "merchant_management_audit_v0624")),
    ("b16a0725_campaign_media_registry.sql", ("loyalty_campaign_media_v0725",)),
    ("b17_0726_program_scoped_pilot_approval.sql", ("merchant_program_pilot_enrollment_v0726", "merchant_program_pilot_audit_v0726")),
    ("b18_0727_campaign_widgets_ai_profiles.sql", ("merchant_campaign_ai_profiles_v0727", "merchant_campaign_ai_edits_v0727", "merchant_campaign_widget_usage_v0727")),
    ("b19_0728_merchant_billing.sql", ("merchant_billing_plans", "merchant_billing_accounts", "merchant_billing_checkouts", "merchant_billing_events", "merchant_billing_invoices", "merchant_billing_email_outbox")),
    ("b20_0729_subscription_management.sql", ("merchant_billing_plan_details", "merchant_billing_ai_usage")),
    ("b21_0730_campaign_widget_delete_retention.sql", ("merchant_campaign_usage_nullable_v0730",)),
)
BASE = ("merchants", "merchant_staff", "stores", "loyalty_programs", "loyalty_promotions", "loyalty_rewards")
DIR = Path(__file__).resolve().parents[1] / "business_migrations" / "versions"
ALTER = "ALTER TABLE merchant_campaign_widget_usage_v0727 ALTER COLUMN promotion_id DROP NOT NULL"

def parsed_url(raw, database):
    # Normalize surrounding whitespace and URL-encoded database names, but
    # never silently change the target database or credentials.
    from urllib.parse import unquote
    try:
        url = make_url(raw.strip())
    except Exception:
        raise RuntimeError(f"Database URL for expected {database} could not be parsed; check Render configuration") from None
    if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg", "postgresql+psycopg2"):
        raise RuntimeError(f"Unsupported PostgreSQL driver for expected {database}")
    if not url.host or not url.username:
        raise RuntimeError(f"Database URL for expected {database} is missing host or username")
    actual = unquote(url.database or "").strip()
    if actual != database:
        # Never log connection strings, user names, hosts, passwords or query parameters.
        safe_name = actual if re.fullmatch(r"[a-zA-Z0-9_]{1,63}", actual) else "<missing or invalid>"
        raise RuntimeError(f"Expected logical database {database}, configured logical database {safe_name}; refusing migration. Correct the Render database URL.")
    return url.set(drivername="postgresql", database=database)

def location(url):
    return (url.host.lower(), url.port or 5432, url.database)

def open_connection(url):
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True, connect_timeout=10)

def statements(path):
    clean = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
    for value in clean.split(";"):
        value = value.strip()
        if not value or value.upper() in ("BEGIN", "COMMIT"):
            continue
        normalized = " ".join(value.split())
        if not (re.match(r"^CREATE (TABLE|INDEX)\b", normalized, re.I) or normalized.lower() == ALTER.lower()):
            raise RuntimeError("Unexpected SQL in " + path.name)
        yield value

def exists(conn, name):
    return conn.execute("SELECT to_regclass(%s) IS NOT NULL", ("public." + name,)).fetchone()[0]

def nullable(conn):
    row = conn.execute("SELECT is_nullable FROM information_schema.columns WHERE table_schema='public' AND table_name='merchant_campaign_widget_usage_v0727' AND column_name='promotion_id'").fetchone()
    return row == ("YES",)

def verify_existing_b13(conn, table):
    """Repair the two independent b13 tables only when existing columns match."""
    expected = {
        "merchant_signup_rates": {
            "bucket_hash": ("character varying", 64, "NO"),
            "window_started_at": ("timestamp without time zone", None, "NO"),
            "attempts": ("integer", None, "NO"),
        },
        "merchant_staff_actions_v1": {
            "id": ("character varying", 36, "NO"),
            "merchant_id": ("character varying", 36, "NO"),
            "actor_id": ("character varying", 36, "NO"),
            "target_id": ("character varying", 36, "NO"),
            "action": ("character varying", 32, "NO"),
            "before_role": ("character varying", 20, "YES"),
            "after_role": ("character varying", 20, "YES"),
            "before_active": ("boolean", None, "YES"),
            "after_active": ("boolean", None, "YES"),
            "created_at": ("timestamp with time zone", None, "NO"),
        },
    }[table]
    columns = conn.execute(
        "SELECT column_name, data_type, character_maximum_length, is_nullable "
        "FROM information_schema.columns WHERE table_schema='public' AND table_name=%s",
        (table,),
    ).fetchall()
    found = {name: (kind, length, nullable) for name, kind, length, nullable in columns}
    primary = conn.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid=to_regclass(%s) AND contype='p'",
        ("public." + table,),
    ).fetchall()
    if any(found.get(name) != definition for name, definition in expected.items()) or primary != [("PRIMARY KEY (" + ("bucket_hash" if table == "merchant_signup_rates" else "id") + ")",)]:
        raise RuntimeError("Existing Business b13 table structure requires review: " + table)

def repair_b10_reward_claim_link(conn, app_role):
    """Complete the additive b10 tables and reward link where absent."""
    table = "loyalty_rewards"
    missing = [name for name in (table, "receipt_claims", "merchants", "loyalty_programs", "merchant_staff") if not exists(conn, name)]
    if missing:
        raise RuntimeError("Business b10 prerequisite tables require review: " + ", ".join(missing))
    column = conn.execute(
        "SELECT data_type, character_maximum_length, is_nullable "
        "FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name='loyalty_rewards' AND column_name='source_claim_id'"
    ).fetchone()
    if column is None:
        conn.execute(
            "ALTER TABLE public.loyalty_rewards ADD COLUMN source_claim_id "
            "VARCHAR(36) REFERENCES public.receipt_claims(id)"
        )
    elif column != ("character varying", 36, "YES"):
        raise RuntimeError("Business b10 reward claim column requires review")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_loyalty_rewards_source_claim_id "
        "ON public.loyalty_rewards(source_claim_id)"
    )
    audit = "loyalty_discount_reconciliation_v067"
    if not exists(conn, audit):
        conn.execute("""
            CREATE TABLE public.loyalty_discount_reconciliation_v067 (
                id VARCHAR(36) PRIMARY KEY,
                reward_id VARCHAR(36) NOT NULL UNIQUE REFERENCES public.loyalty_rewards(id),
                merchant_id VARCHAR(36) NOT NULL REFERENCES public.merchants(id),
                program_id VARCHAR(36) NOT NULL REFERENCES public.loyalty_programs(id),
                source_claim_id VARCHAR(36) REFERENCES public.receipt_claims(id),
                consumer_id VARCHAR(100) NOT NULL,
                staff_id VARCHAR(36) NOT NULL REFERENCES public.merchant_staff(id),
                sale_reference VARCHAR(120) NOT NULL,
                sale_amount_minor INTEGER NOT NULL,
                discount_minor INTEGER NOT NULL,
                currency VARCHAR(3) NOT NULL,
                verification_source VARCHAR(32) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL
            )
        """)
    for suffix, column in (("merchant", "merchant_id"), ("customer", "consumer_id"), ("reward", "reward_id")):
        conn.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {} ON public.{} ({})").format(
            sql.Identifier("ix_discount_reconciliation_v067_" + suffix),
            sql.Identifier(audit), sql.Identifier(column)))
    if not conn.execute("SELECT has_table_privilege(%s, %s, 'SELECT,INSERT,UPDATE,DELETE')", (app_role, "public." + audit)).fetchone()[0]:
        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{} TO {}").format(
            sql.Identifier(audit), sql.Identifier(app_role)))

def repair_legacy_business_schema(conn, app_role):
    for column, length in (("media_url", 900), ("media_type", 40), ("media_alt", 160)):
        present = conn.execute(
            "SELECT data_type, character_maximum_length, is_nullable "
            "FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name='loyalty_promotions' AND column_name=%s", (column,)
        ).fetchone()
        if present is None:
            conn.execute(sql.SQL("ALTER TABLE public.loyalty_promotions ADD COLUMN {} VARCHAR({})").format(
                sql.Identifier(column), sql.Literal(length)))
        elif present != ("character varying", length, "YES"):
            raise RuntimeError("Business promotion media column requires review: " + column)
    ddl = {
        "merchant_pilot_enrollment_v0612": """CREATE TABLE public.merchant_pilot_enrollment_v0612 (
            merchant_id VARCHAR(36) PRIMARY KEY REFERENCES public.merchants(id),
            status VARCHAR(24) NOT NULL CONSTRAINT ck_pilot_enrollment_status_v0612
                CHECK (status IN ('requested','approved','denied','revoked')),
            requested_by_staff_id VARCHAR(36) REFERENCES public.merchant_staff(id),
            reviewed_by_staff_id VARCHAR(36) REFERENCES public.merchant_staff(id),
            requested_at TIMESTAMPTZ NOT NULL,
            reviewed_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL
        )""",
        "merchant_pilot_audit_v0612": """CREATE TABLE public.merchant_pilot_audit_v0612 (
            id VARCHAR(36) PRIMARY KEY,
            merchant_id VARCHAR(36) NOT NULL REFERENCES public.merchants(id),
            actor_staff_id VARCHAR(36) NOT NULL REFERENCES public.merchant_staff(id),
            action VARCHAR(24) NOT NULL,
            old_status VARCHAR(24) NOT NULL,
            new_status VARCHAR(24) NOT NULL,
            note TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )""",
        "merchant_store_google_place_v0618": """CREATE TABLE public.merchant_store_google_place_v0618 (
            store_id VARCHAR(36) PRIMARY KEY REFERENCES public.stores(id),
            merchant_id VARCHAR(36) NOT NULL REFERENCES public.merchants(id),
            place_id VARCHAR(255) NOT NULL,
            linked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""",
        "loyalty_customer_claim_codes_v12": """CREATE TABLE public.loyalty_customer_claim_codes_v12 (
            claim_id VARCHAR(36) PRIMARY KEY REFERENCES public.receipt_claims(id),
            merchant_id VARCHAR(36) NOT NULL REFERENCES public.merchants(id),
            code_hash VARCHAR(64) NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            unlocked_by_staff VARCHAR(36) REFERENCES public.merchant_staff(id),
            unlocked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL
        )""",
    }
    for name, create in ddl.items():
        if not exists(conn, name):
            conn.execute(create)
        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{} TO {}").format(
            sql.Identifier(name), sql.Identifier(app_role)))
    indexes = (
        ("ix_pilot_enrollment_status_v0612", "merchant_pilot_enrollment_v0612", "status"),
        ("ix_pilot_audit_merchant_v0612", "merchant_pilot_audit_v0612", "merchant_id"),
        ("ix_merchant_store_google_place_v0618_merchant", "merchant_store_google_place_v0618", "merchant_id"),
        ("ix_loyalty_customer_claim_codes_v12_merchant_id", "loyalty_customer_claim_codes_v12", "merchant_id"),
    )
    for index, table, column in indexes:
        conn.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {} ON public.{} ({})").format(
            sql.Identifier(index), sql.Identifier(table), sql.Identifier(column)))

def identity(conn):
    return conn.execute("SELECT current_database(), current_user, inet_server_addr()::text, inet_server_port()").fetchone()

def run():
    if os.getenv("APP_ENV", "").strip().lower() != "production" or os.getenv("PRUVS_PLATFORM_COMBINED_STAGING", "").strip().lower() == "true":
        raise RuntimeError("Production Business migration requires production mode")
    core = parsed_url(os.environ["DATABASE_URL"], "pruvio")
    app = parsed_url(os.environ["BUSINESS_DATABASE_URL"], "pruvs_business")
    owner = parsed_url(os.getenv("BUSINESS_MIGRATION_DATABASE_URL") or os.environ["BUSINESS_DATABASE_URL"], "pruvs_business")
    if location(core) == location(app) or location(app) != location(owner):
        raise RuntimeError("Unexpected production database routing")
    with open_connection(app) as app_conn, open_connection(owner) as conn:
        app_id, owner_id = identity(app_conn), identity(conn)
        if app_id[0] != "pruvs_business" or owner_id[0] != "pruvs_business" or app_id[2:] != owner_id[2:]:
            raise RuntimeError("Production Business database identity mismatch")
        app_role = app_id[1]
        with conn.transaction():
            conn.execute("SET LOCAL search_path TO public, pg_catalog")
            conn.execute("SET LOCAL lock_timeout TO '5s'")
            conn.execute("SET LOCAL statement_timeout TO '30s'")
            if not conn.execute("SELECT pg_try_advisory_xact_lock(76114621, 643)").fetchone()[0]:
                raise RuntimeError("Another Business migration is running")
            if not all(exists(conn, table) for table in BASE):
                raise RuntimeError("Business base schema missing; no migrations applied")
            for filename, tables in MIGRATIONS:
                present = [exists(conn, table) for table in tables]
                if all(present):
                    if filename.startswith("b21_") and not nullable(conn):
                        raise RuntimeError("Business b21 marker exists but nullable column does not match")
                    continue
                if any(present):
                    if filename != "b13a0623_merchant_accounts.sql":
                        raise RuntimeError("Partially installed migration requires review: " + filename)
                    for table, installed in zip(tables, present):
                        if installed:
                            verify_existing_b13(conn, table)
                for statement in statements(DIR / filename):
                    conn.execute(statement)
                if not all(exists(conn, table) for table in tables):
                    raise RuntimeError("Business migration verification failed: " + filename)
                if filename.startswith("b21_") and not nullable(conn):
                    raise RuntimeError("Business nullable-column verification failed")
                if owner_id[1] != app_role:
                    for table in tables:
                        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{} TO {}").format(sql.Identifier(table), sql.Identifier(app_role)))
            repair_b10_reward_claim_link(conn, app_role)
            repair_legacy_business_schema(conn, app_role)
            for _, tables in MIGRATIONS:
                for table in tables:
                    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                        if not conn.execute("SELECT has_table_privilege(%s, %s, %s)", (app_role, "public." + table, privilege)).fetchone()[0]:
                            raise RuntimeError("Missing Business application grant: " + table)
            if not nullable(conn):
                raise RuntimeError("Required Business migration b21 not verified")
    print("Production Business 0.6.43 additive migrations committed and grants verified.", flush=True)

if __name__ == "__main__":
    run()

