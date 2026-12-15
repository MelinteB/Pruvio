"""Stable internal administrator identifiers; never grant roles from email."""
import hashlib
ADMIN_DOMAIN = '@admin.pruvs.invalid'

def is_internal_admin_email(email):
    return str(email or '').strip().lower().endswith(ADMIN_DOMAIN)

def admin_identity_email(email):
    normalized = str(email or '').strip().lower()
    if not normalized or is_internal_admin_email(normalized):
        raise ValueError('Invalid public administrator email')
    return 'operator-' + hashlib.sha256(normalized.encode('utf-8')).hexdigest() + ADMIN_DOMAIN
