"""Production ASGI entrypoint for the Pruvs Core and Business platform.

Core and Business keep separate application objects, authentication domains and
PostgreSQL databases. Database migrations are deliberately not executed during
startup; Render's reviewed pre-deploy step owns schema changes.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from app.startup_diagnostics import schema_columns, startup_phase
from sqlalchemy.engine import make_url
from app.access_privacy import install_private_access_logs

install_private_access_logs()


if os.getenv("APP_ENV", "").strip().lower() != "production":
    raise RuntimeError("The production platform entrypoint requires APP_ENV=production")

core_url = os.environ.get("DATABASE_URL", "").strip()
business_url = os.environ.get("BUSINESS_DATABASE_URL", "").strip()
if not core_url or not business_url:
    raise RuntimeError("Both Core DATABASE_URL and BUSINESS_DATABASE_URL are required")
def postgres_database(url):
    address = make_url(url)
    return ((address.host or '').lower(), address.port or 5432, address.database)

if postgres_database(core_url) == postgres_database(business_url):
    raise RuntimeError("Core and Business must use separate logical databases")

# Business owns /business and its own assets. Disable its root UI mount before
# import so it cannot shadow Core's routes.
os.environ["PRUVS_BUSINESS_SERVE_UI"] = "false"
os.environ["PRUVS_PLATFORM_COMBINED_PRODUCTION"] = "true"
from app.react_main import app as core_app
from business.main import app as business_app
from business.ui_host import mount_business_ui

business_dist = Path(__file__).resolve().parents[1] / "business_frontend" / "dist"
mount_business_ui(business_app, dist_dir=business_dist, enabled=True)

@asynccontextmanager
async def lifespan(platform):
    from business.db import Base as BusinessBase, engine as business_engine
    from sqlalchemy import inspect, text
    with startup_phase('production_business_schema'), business_engine().connect() as connection:
        if connection.scalar(text("SELECT current_database()")) != "pruvs_business":
            raise RuntimeError("Unexpected production Business database")
        inspector = inspect(connection)
        missing = []
        columns=schema_columns(inspector,BusinessBase.metadata.tables)
        for name, table in BusinessBase.metadata.tables.items():
            actual=columns[name]
            missing.extend(name + "." + column for column in sorted(set(table.columns.keys()) - actual))
        if missing:
            raise RuntimeError("Production Business migration missing schema: " + ", ".join(missing))
    # Explicit, temporary operator-controlled bootstrap only: no DDL,
    # no merchant promotion, no changes to existing account passwords.
    if os.getenv("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED", "").strip().lower() == "true":
        import subprocess
        import sys
        import logging
        script = Path(__file__).resolve().parents[1] / "scripts" / "provision_production_business_admin.py"
        try:
            subprocess.run([sys.executable, str(script)], timeout=40, check=False)
        except (OSError, subprocess.TimeoutExpired):
            logging.getLogger("pruvs.platform").warning("Explicit Business admin bootstrap did not complete.")
    async with core_app.router.lifespan_context(core_app):
        platform.state.startup_ready=True
        try:yield
        finally:platform.state.startup_ready=False

app = FastAPI(title="Pruvs Platform", lifespan=lifespan)
@app.get('/platform-health',include_in_schema=False)
def platform_health():
    ready=getattr(app.state,'startup_ready',False) and (business_dist/'index.html').is_file()
    return JSONResponse({'status':'ready' if ready else 'unavailable'},status_code=200 if ready else 503,headers={'Cache-Control':'no-store'})

@app.get("/business-admin", include_in_schema=False)
@app.get("/business-admin/", include_in_schema=False)
async def business_admin_portal():
    return FileResponse(str(business_dist / "index.html"), media_type="text/html",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

app.mount("/business", business_app, name="pruvs-business")
app.mount("/", core_app, name="pruvs-core")

