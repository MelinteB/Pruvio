"""Check both mounted Business environments without accessing live services."""
import importlib.util
from pathlib import Path
import pytest
from fastapi import HTTPException

SOURCE = Path(__file__).resolve().parents[1] / "app" / "react_app" / "loyalty_gateway.py"
spec = importlib.util.spec_from_file_location("gateway_route_under_test", SOURCE)
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)

@pytest.fixture(autouse=True)
def config(monkeypatch):
    for name in ("PRUVS_PLATFORM_COMBINED_STAGING", "PRUVS_PLATFORM_COMBINED_PRODUCTION",
                 "PRUVS_LOYALTY_LOCAL_HTTP", "PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PRUVS_LOYALTY_ENABLED", "true")
    monkeypatch.setenv("PRUVS_BRIDGE_SECRET", "x" * 40)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("PRUVS_BUSINESS_API_URL", "https://example.test")

def test_combined_production_routes_to_mounted_business(monkeypatch):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    monkeypatch.setenv("PORT", "11000")
    assert gateway.config()[0] == "http://127.0.0.1:11000/business"

def test_combined_production_default_port(monkeypatch):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    assert gateway.config()[0] == "http://127.0.0.1:10000/business"

def test_combined_staging_unchanged(monkeypatch):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING", "true")
    monkeypatch.setenv("PORT", "12000")
    assert gateway.config()[0] == "http://127.0.0.1:12000/business"

def test_standalone_https_unchanged():
    assert gateway.config()[0] == "https://example.test"

@pytest.mark.parametrize("port", ["0", "65536", "abc", "10000/path", ""])
def test_invalid_production_port_fails_closed(monkeypatch, port):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    monkeypatch.setenv("PORT", port)
    with pytest.raises(HTTPException) as exc:
        gateway.config()
    assert exc.value.status_code == 503

def test_conflicting_modes_fail_closed(monkeypatch):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING", "true")
    with pytest.raises(HTTPException) as exc:
        gateway.config()
    assert exc.value.status_code == 503

def test_production_flag_rejected_in_development(monkeypatch):
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_PRODUCTION", "true")
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(HTTPException) as exc:
        gateway.config()
    assert exc.value.status_code == 503
