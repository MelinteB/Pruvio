"""Login feature availability must fail closed without leaking secrets."""
import importlib.util
from pathlib import Path
import pytest

source = Path(__file__).resolve().parents[1] / "business" / "login_options.py"
spec = importlib.util.spec_from_file_location("login_options_test", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

@pytest.fixture(autouse=True)
def config(monkeypatch):
    for name in ("PRUVS_BUSINESS_MERCHANT_SIGNUP_ENABLED",
                 "PRUVS_BUSINESS_PASSWORD_RESET_ENABLED", "PRUVS_BUSINESS_OTP_SECRET",
                 "RESEND_API_KEY", "RESEND_FROM_EMAIL", "PRUVS_BUSINESS_PUBLIC_ORIGIN"):
        monkeypatch.delenv(name, raising=False)

def setup(monkeypatch):
    monkeypatch.setenv("PRUVS_BUSINESS_MERCHANT_SIGNUP_ENABLED", "true")
    monkeypatch.setenv("PRUVS_BUSINESS_PASSWORD_RESET_ENABLED", "true")
    monkeypatch.setenv("PRUVS_BUSINESS_OTP_SECRET", "x" * 40)
    monkeypatch.setenv("RESEND_API_KEY", "dummy")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "sender@example.test")
    monkeypatch.setenv("PRUVS_BUSINESS_PUBLIC_ORIGIN", "https://pruvs.io")

def test_default_disabled():
    assert module.login_options() == {"merchant_signup": False, "password_recovery": False}

def test_enabled_with_required_configuration(monkeypatch):
    setup(monkeypatch)
    assert module.login_options() == {"merchant_signup": True, "password_recovery": True}

@pytest.mark.parametrize("key", ["RESEND_API_KEY", "RESEND_FROM_EMAIL", "PRUVS_BUSINESS_OTP_SECRET"])
def test_missing_shared_dependency(monkeypatch, key):
    setup(monkeypatch)
    monkeypatch.delenv(key)
    assert module.login_options() == {"merchant_signup": False, "password_recovery": False}

def test_flags_independent(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setenv("PRUVS_BUSINESS_MERCHANT_SIGNUP_ENABLED", "false")
    assert module.login_options() == {"merchant_signup": False, "password_recovery": True}

@pytest.mark.parametrize("origin", ["http://pruvs.io", "https://pruvs.io/path", "", "https://user@pruvs.io"])
def test_recovery_requires_https_origin(monkeypatch, origin):
    setup(monkeypatch)
    monkeypatch.setenv("PRUVS_BUSINESS_PUBLIC_ORIGIN", origin)
    assert module.login_options() == {"merchant_signup": True, "password_recovery": False}
