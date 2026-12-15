"""Explicit, first-admin-only production Business provisioning.

Run after production schema migrations. Never reads staging credentials,
promotes a merchant account, changes an existing password, or creates a second admin.
"""
import os
import re
import uuid
from datetime import datetime, timezone

from argon2 import PasswordHasher
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from business.admin_identity import admin_identity_email, is_internal_admin_email
from apply_business_0643_production import parsed_url, open_connection

OPS_NAME = "Pruvs Platform Operations"


def provision(conn, email, password):
    alias = admin_identity_email(email)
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
            "SELECT s.email, s.active, m.status, s.id FROM public.merchant_staff s "
            "JOIN public.merchants m ON m.id=s.merchant_id "
            "WHERE s.role='platform_admin' LIMIT 1"
        ).fetchone()
        if existing:
            if existing[0].lower() not in (email, alias) or not existing[1] or existing[2] != "active":
                return "existing_admin"
            if existing[0].lower() == alias:
                return "existing_matching_active"
            # Move only the already-authorized administrator's internal identifier.
            # Public login email, role, tenant, password and token version remain unchanged.
            if conn.execute("SELECT 1 FROM public.merchant_staff WHERE lower(email)=%s LIMIT 1",
                            (alias,)).fetchone():
                return "internal_identity_conflict"
            conn.execute("UPDATE public.merchant_staff SET email=%s WHERE id=%s AND role='platform_admin'",
                         (alias, existing[3]))
            return "existing_matching_active"
        if conn.execute("SELECT 1 FROM public.merchant_staff WHERE lower(email)=%s LIMIT 1",
                        (alias,)).fetchone():
            return "internal_identity_conflict"
        # Create a dedicated platform operations merchant; never attach to a
        # preexisting merchant identified only by its display name.
        merchant_id, staff_id = str(uuid.uuid4()), str(uuid.uuid4())
        password_hash = PasswordHasher().hash(password)
        conn.execute("INSERT INTO public.merchants (id,name,status,created_at) VALUES (%s,%s,'active',%s)",
                     (merchant_id, OPS_NAME, datetime.now(timezone.utc)))
        conn.execute("INSERT INTO public.merchant_staff (id,merchant_id,email,password_hash,role,active) "
                     "VALUES (%s,%s,%s,%s,'platform_admin',TRUE)",
                     (staff_id, merchant_id, alias, password_hash))
    return "created"


def inspect_existing(conn, email):
    """Log limited status for the configured bootstrap email; never expose identity or credentials."""
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        row = conn.execute(
            "SELECT s.role, s.active, m.status, "
            "EXISTS (SELECT 1 FROM public.merchant_signups g "
            "WHERE g.merchant_id=s.merchant_id AND lower(g.owner_email)=lower(s.email) "
            "AND g.email_verified_at IS NOT NULL), "
            "COALESCE((SELECT l.review_status FROM public.merchant_legal_profiles l "
            "WHERE l.merchant_id=s.merchant_id LIMIT 1), 'missing') "
            "FROM public.merchant_staff s JOIN public.merchants m ON m.id=s.merchant_id "
            "WHERE lower(s.email)=%s LIMIT 1", (email,)
        ).fetchone()
    if row is None:
        return "no matching staff"
    role = row[0] if row[0] in ("owner", "manager", "staff", "platform_admin") else "other"
    merchant = row[2] if row[2] in ("active", "pending", "suspended", "archived") else "other"
    review = row[4] if row[4] in ("approved", "pending_review", "rejected", "missing") else "other"
    return (f"role={role}, staff_active={bool(row[1])}, merchant_status={merchant}, "
            f"signup_email_verified={bool(row[3])}, legal_review={review}")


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
    if len(email) > 255 or is_internal_admin_email(email) or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        print("Production Business admin bootstrap: skipped (missing or invalid email).", flush=True)
        return
    if not 20 <= len(password) <= 128:
        print("Production Business admin bootstrap: skipped (password must be 20–128 characters).", flush=True)
        return
    messages = {
        "created": "created first administrator; remove temporary bootstrap variables now",
        "existing_matching_active": "matching active administrator already exists; password unchanged",
        "existing_admin": "an administrator already exists; no account or password changed",
        "internal_identity_conflict": "reserved administrator identity is already occupied; no account changed",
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
