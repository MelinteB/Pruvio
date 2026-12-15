"""Staging experiment: one ASGI worker hosts Pruvs Core and Pruvs Business.

The applications preserve separate FastAPI objects, auth, API prefixes, databases,
and release cycles. No production service should use this entry point.
"""
from __future__ import annotations

import os
import logging
from time import perf_counter
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from app.startup_diagnostics import schema_columns, startup_phase
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

if os.getenv("PRUVS_PLATFORM_COMBINED_STAGING", "").strip().lower() != "true":
    raise RuntimeError("Combined platform is disabled outside the isolated staging experiment")

core_url = os.environ.get("DATABASE_URL", "")
business_url = os.environ.get("BUSINESS_DATABASE_URL", "")
if not core_url or not business_url:
    raise RuntimeError("Both Core DATABASE_URL and BUSINESS_DATABASE_URL are required")

core_db = make_url(core_url)
business_db = make_url(business_url)
if core_db.database != "pruvs_core_staging":
    raise RuntimeError("Refusing to start combined staging on a non-staging Core database")
if business_db.database != "pruvs_business_staging":
    raise RuntimeError("Refusing to start combined staging on a non-staging Business database")
if core_url == business_url:
    raise RuntimeError("Core and Business may not share the same logical database")

# Both logical staging DBs live on the same verified Render PostgreSQL
# instance but use DIFFERENT dedicated roles. Never reuse Core credentials
# to access Business; PostgreSQL correctly denies cross-database CONNECT.
EXPECTED_STAGE_HOST = "dpg-dacoe2rm8hqs73binaq0-a"
if os.getenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "").lower() == "true":
    raise RuntimeError("Combined staging cannot run with production mode enabled")
for name, url in (("Core", core_db), ("Business", business_db)):
    if EXPECTED_STAGE_HOST not in (url.host or ""):
        raise RuntimeError(name + " staging URL points to the wrong database server")
    if url.drivername not in ("postgres", "postgresql", "postgresql+psycopg"):
        raise RuntimeError(name + " staging requires PostgreSQL")
if core_db.username == business_db.username:
    raise RuntimeError("Combined staging requires separate Core and Business database roles")
logging.getLogger("pruvs.staging.platform").warning(
    "Combined staging: verified isolated Core and Business DB connections configured"
)

# The Business ASGI app is mounted under /business. Disable its standalone
# root-level UI mounting before importing it and mount dist under the sub-app.
os.environ["PRUVS_BUSINESS_SERVE_UI"] = "false"
from app.react_main import app as core_app
from app.db.database import engine as core_engine, Base as CoreBase
from business.main import app as business_app
from business.db import engine as business_engine, Base as BusinessBase
from business.models_v0618 import MerchantStorePlace
from business.ui_host import mount_business_ui

business_dist = Path(__file__).resolve().parents[1] / "business_frontend" / "dist"
mount_business_ui(business_app, dist_dir=business_dist, enabled=True)

def _verify_schema(connection, expected_database, mapped_tables, required_tables):
    if connection.scalar(text("SELECT current_database()")) != expected_database:
        raise RuntimeError("Staging database selection unexpectedly changed")
    if connection.scalar(text("SELECT to_regnamespace('public')")) is None:
        raise RuntimeError("Missing public schema in " + expected_database + "; verify staging migration")
    inspector = inspect(connection)
    existing = set(inspector.get_table_names(schema="public"))
    missing = (set(mapped_tables) | required_tables) - existing
    if missing:
        raise RuntimeError("Staging schema mismatch in " + expected_database
                           + "; required tables missing: " + ", ".join(sorted(missing)))
    columns = schema_columns(inspector, mapped_tables, schema="public")
    for name in mapped_tables:
        model = mapped_tables[name]
        expected_columns = set(model.columns.keys())
        actual_columns = columns[name]
        absent_columns = expected_columns - actual_columns
        if absent_columns:
            raise RuntimeError("Staging schema mismatch: missing " + name + " columns "
                               + ", ".join(sorted(absent_columns)))
    if expected_database == "pruvs_core_staging":
        unique_username = any(
            index["name"] == "ix_users_username_key" and bool(index["unique"])
            for index in inspector.get_indexes("users", schema="public")
        )
        if not unique_username:
            raise RuntimeError("Core staging missing unique username index; migrate before boot")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Mounted FastAPI sub-apps do not automatically run their own lifespans.
    # Validate the already-rebuilt Core and Business schemas before startup.
    # Nothing below ever wipes a table or touches the production DB names.
    with startup_phase('core_schema'), core_engine.connect() as conn:
        _verify_schema(conn, "pruvs_core_staging", CoreBase.metadata.tables,
                       {"users", "pruvs_social_accounts"})
    with startup_phase('business_schema'), business_engine().begin() as conn:
        # Billing can remain read-only until its separate additive migration is installed.
        from business.billing_models import (BusinessBillingPlan, BusinessBillingAccount,
            BusinessBillingCheckout, BusinessBillingEvent, BusinessBillingInvoice, BusinessBillingEmail)
        billing_tables = {m.__tablename__ for m in (BusinessBillingPlan, BusinessBillingAccount,
            BusinessBillingCheckout, BusinessBillingEvent, BusinessBillingInvoice, BusinessBillingEmail)}
        optional_v0729 = {"merchant_billing_plan_details", "merchant_billing_ai_usage"}
        installed = set(inspect(conn).get_table_names(schema="public"))
        mapped = {name: table for name,table in BusinessBase.metadata.tables.items()
                  if (name not in billing_tables or billing_tables.issubset(installed))
                  and (name not in optional_v0729 or optional_v0729.issubset(installed))}
        _verify_schema(conn, "pruvs_business_staging", mapped,
                       {"merchants", "merchant_staff",
                        "merchant_staff_actions_v1", "merchant_signup_rates"})
        # The migration already created all tables. Runtime must never own or
        # create tables, including Google Places links.
    # Idempotent staging-only catalog data initialization, no schema changes.
    from app.db.database import SessionLocal
    from app.react_app.plan_catalog import seed_staging_core_catalog
    with startup_phase('core_catalog'), SessionLocal() as db:
        seed_staging_core_catalog(db)
    # Verify the sandbox price mappings before enabling either checkout.
    from app.react_app.staging_stripe_catalog import bootstrap
    from business.db import SessionLocal as BusinessSession
    with startup_phase('stripe_sandbox_catalog'), SessionLocal() as core_session, BusinessSession()() as merchant_session:
        bootstrap(core_session, merchant_session)
    started = perf_counter()
    async with core_app.router.lifespan_context(core_app):
        logging.getLogger('pruvs.startup').warning('phase=core_lifespan status=ready duration_ms=%d', round((perf_counter()-started)*1000))
        _app.state.startup_ready = True
        try:
            yield
        finally:
            _app.state.startup_ready = False

app = FastAPI(title="Pruvs Platform (Staging Experiment)", lifespan=lifespan)
@app.get('/platform-health', include_in_schema=False)
def platform_health():
    # No external calls per probe; startup has already verified both schemas.
    ready = getattr(app.state, 'startup_ready', False) and (business_dist/'index.html').is_file()
    return JSONResponse({'status': 'ready' if ready else 'unavailable'}, status_code=200 if ready else 503, headers={'Cache-Control':'no-store'})

# Order matters: /business must come before the Core root catch-all.
@app.get("/business-admin", include_in_schema=False)
@app.get("/business-admin/", include_in_schema=False)
async def business_admin_portal():
    return FileResponse(str(business_dist / "index.html"), media_type="text/html",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

app.mount("/business", business_app, name="pruvs-business")
app.mount("/", core_app, name="pruvs-core")
