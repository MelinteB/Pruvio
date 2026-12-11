"""Explicit additive migration runner. Run only on a reviewed release.
No provisioning, account promotion or billing changes.
"""
import argparse
import os
from pathlib import Path
from psycopg import sql
from apply_business_0643_production import parsed_url, location, open_connection, identity, exists

MIGRATIONS = (
    ("b22_issue81_admin_foundation.sql", ("platform_admin_grants","platform_admin_guard",
        "platform_admin_audit","platform_ai_script_versions","platform_ai_script_publications")),
    ("b23_issue81_admin_sessions.sql", ("platform_admin_challenges",)),
)
DIR = Path(__file__).resolve().parents[1] / "business_migrations" / "versions"
SEED = "INSERT INTO platform_admin_guard(id) VALUES (1)"


def run(expected):
    stage = os.getenv("PRUVS_PLATFORM_COMBINED_STAGING","").lower()=="true"
    if expected=="pruvs_business_staging":
        if not stage:
            raise RuntimeError("Staging mode required")
        core_name="pruvs_core_staging"
        owner_var="PRUVS_STAGING_MIGRATION_DATABASE_URL"
    elif expected=="pruvs_business":
        if stage or os.getenv("APP_ENV","").lower()!="production":
            raise RuntimeError("Production mode required")
        if os.getenv("PRUVS_ISSUE81_PRODUCTION_MIGRATION_APPROVED","")!="true":
            raise RuntimeError("Explicit production migration approval required")
        core_name="pruvio"
        owner_var="BUSINESS_MIGRATION_DATABASE_URL"
    else:
        raise RuntimeError("Unsupported migration target")
    raw=os.environ["BUSINESS_DATABASE_URL"]
    core=parsed_url(os.environ["DATABASE_URL"],core_name)
    app=parsed_url(raw,expected)
    owner=parsed_url(os.getenv(owner_var) or raw,expected)
    if location(core)==location(app) or location(owner)!=location(app):
        raise RuntimeError("Unexpected database routing")
    with open_connection(app) as runtime, open_connection(owner) as conn:
        runtime_id, owner_id=identity(runtime),identity(conn)
        if runtime_id[0]!=expected or owner_id[0]!=expected or runtime_id[2:]!=owner_id[2:]:
            raise RuntimeError("Database identity mismatch")
        role=runtime_id[1]
        with conn.transaction():
            conn.execute("SET LOCAL search_path TO public, pg_catalog")
            conn.execute("SET LOCAL lock_timeout TO '5s'")
            conn.execute("SET LOCAL statement_timeout TO '30s'")
            if not conn.execute("SELECT pg_try_advisory_xact_lock(76114621, 643)").fetchone()[0]:
                raise RuntimeError("Another Business migration is running")
            if not exists(conn,"merchant_staff"):
                raise RuntimeError("Merchant schema missing")
            for filename,tables in MIGRATIONS:
                present=[exists(conn,name) for name in tables]
                if any(present) and not all(present):
                    raise RuntimeError("Partial migration requires review: "+filename)
                if not all(present):
                    contents="\n".join(line.split("--",1)[0] for line in (DIR/filename).read_text().splitlines())
                    for statement in contents.split(";"):
                        statement=statement.strip()
                        if not statement:
                            continue
                        if not statement.upper().startswith("CREATE TABLE ") and statement!=SEED:
                            raise RuntimeError("Unexpected migration statement")
                        conn.execute(statement)
                    if not all(exists(conn,name) for name in tables):
                        raise RuntimeError("Migration not installed")
                for name in tables:
                    if role!=owner_id[1]:
                        privileges=sql.SQL("SELECT, INSERT") if name in ("platform_admin_audit","platform_ai_script_versions") else sql.SQL("SELECT, INSERT, UPDATE, DELETE")
                        conn.execute(sql.SQL("GRANT {} ON TABLE public.{} TO {}").format(privileges,sql.Identifier(name),sql.Identifier(role)))
                    required=("SELECT","INSERT") if name in ("platform_admin_audit","platform_ai_script_versions") else ("SELECT","INSERT","UPDATE","DELETE")
                    for privilege in required:
                        if not conn.execute("SELECT has_table_privilege(%s,%s,%s)",(role,"public."+name,privilege)).fetchone()[0]:
                            raise RuntimeError("Missing runtime table permission: "+name)
            if conn.execute("SELECT count(*) FROM platform_admin_guard WHERE id=1").fetchone()[0]!=1:
                raise RuntimeError("Guard row missing")
    print("Issue 81 additive migrations verified.",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--expected-database",required=True,choices=["pruvs_business_staging","pruvs_business"])
    run(parser.parse_args().expected_database)
