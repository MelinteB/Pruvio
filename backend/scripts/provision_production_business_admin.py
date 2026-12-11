"""Explicit, first-admin-only production Business provisioning.

Run after production schema migrations. Never reads staging credentials,
promotes a merchant account, changes a password, or creates a second admin.
"""
import os
import re
import uuid
from datetime import datetime, timezone

from argon2 import PasswordHasher
from apply_business_0643_production import parsed_url, open_connection

OPS_NAME = "Pruvs Platform Operations"


def provision(conn, email, password):
    with conn.transaction():
        if conn.execute("SELECT current_database()").fetchone()[0] != "pruvs_business":
            raise RuntimeError("Unexpected Business database")
        conn.execute("SET LOCAL search_path TO public, pg_catalog")
        conn.execute("SET LOCAL lock_timeout TO '5s'")
        conn.execute("SET LOCAL statement_timeout TO '30s'")
        if not conn.execute("SELECT pg_try_advisory_xact_lock(76114621, 644)").fetchone()[0]:
            return "busy"
        # Serialize first-admin creation against other staff writes.
        conn.execute("LOCK TABLE public.merchant_staff IN SHARE ROW EXCLUSIVE MODE")
        existing = conn.execute(
            "SELECT s.email, s.active, m.status FROM public.merchant_staff s "
            "JOIN public.merchants m ON m.id=s.merchant_id "
            "WHERE s.role='platform_admin' LIMIT 1"
        ).fetchone()
        if existing:
            return ("existing_matching_active" if existing[0].lower() == email
                    and existing[1] and existing[2] == "active" else "existing_admin")
        if conn.execute("SELECT 1 FROM public.merchant_staff WHERE lower(email)=%s LIMIT 1",
                        (email,)).fetchone():
            return "email_in_use"
        # Create a dedicated platform operations merchant; never attach to a
        # preexisting merchant identified only by its display name.
        merchant_id, staff_id = str(uuid.uuid4()), str(uuid.uuid4())
        password_hash = PasswordHasher().hash(password)
        conn.execute("INSERT INTO public.merchants (id,name,status,created_at) VALUES (%s,%s,'active',%s)",
                     (merchant_id, OPS_NAME, datetime.now(timezone.utc)))
        conn.execute("INSERT INTO public.merchant_staff (id,merchant_id,email,password_hash,role,active) "
                     "VALUES (%s,%s,%s,%s,'platform_admin',TRUE)",
                     (staff_id, merchant_id, email, password_hash))
    return "created"


def run():
    if os.getenv("PRUVS_PROD_ADMIN_BOOTSTRAP_ENABLED", "").strip().lower() != "true":
        print("Production Business admin bootstrap: disabled.", flush=True)
        return
    if (os.getenv("APP_ENV", "").strip().lower() != "production"
            or os.getenv("PRUVS_PLATFORM_COMBINED_STAGING", "").strip().lower() == "true"):
        print("Production Business admin bootstrap: refused (not production).", flush=True)
        return
    email = os.getenv("PRUVS_PROD_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("PRUVS_PROD_ADMIN_PASSWORD", "")
    if len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        print("Production Business admin bootstrap: skipped (missing or invalid email).", flush=True)
        return
    if not 20 <= len(password) <= 128:
        print("Production Business admin bootstrap: skipped (password must be 20–128 characters).", flush=True)
        return
    messages = {
        "created": "created first administrator; remove temporary bootstrap variables now",
        "existing_matching_active": "matching active administrator already exists; password unchanged",
        "existing_admin": "an administrator already exists; no account or password changed",
        "email_in_use": "email already belongs to a staff account; no promotion or password change",
        "busy": "another bootstrap is running; no account changed",
    }
    try:
        # Use the runtime Business database role, not the Core or migration owner.
        url = parsed_url(os.environ["BUSINESS_DATABASE_URL"], "pruvs_business")
        with open_connection(url) as conn:
            result = provision(conn, email, password)
    except Exception:
        # No SQL parameters, email addresses, password hashes, URLs or secrets in build logs.
        print("Production Business admin bootstrap: failed safely; inspect database privileges and configuration.", flush=True)
        return
    print("Production Business admin bootstrap: " + messages[result] + ".", flush=True)


if __name__ == "__main__":
    run()
