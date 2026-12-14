"""Public, secret-free login feature availability for the merchant UI."""
import os
from urllib.parse import urlparse


def login_options():
    email_ready = bool(os.getenv("RESEND_API_KEY", "").strip() and
                       os.getenv("RESEND_FROM_EMAIL", "").strip())
    otp_ready = len(os.getenv("PRUVS_BUSINESS_OTP_SECRET", "")) >= 32
    origin = os.getenv("PRUVS_BUSINESS_PUBLIC_ORIGIN", "").strip().rstrip("/")
    try:
        p = urlparse(origin)
        origin_ready = bool(p.scheme == "https" and p.hostname and not
                            (p.username or p.password or p.path or p.query or p.fragment))
    except ValueError:
        origin_ready = False
    return {
        "merchant_signup": (
            os.getenv("PRUVS_BUSINESS_MERCHANT_SIGNUP_ENABLED", "false").lower() == "true"
            and email_ready and otp_ready
        ),
        "password_recovery": (
            os.getenv("PRUVS_BUSINESS_PASSWORD_RESET_ENABLED", "false").lower() == "true"
            and email_ready and otp_ready and origin_ready
        ),
    }
