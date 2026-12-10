"""Stripe configuration guardrails; no network calls or real credentials."""
import pytest
from fastapi import HTTPException
from app.react_app import billing

@pytest.fixture
def test_config(monkeypatch):
    monkeypatch.setenv("PRUVS_STRIPE_ENABLED", "true")
    monkeypatch.setenv("PRUVS_STRIPE_MODE", "test")
    monkeypatch.setenv("PRUVS_PLATFORM_COMBINED_STAGING", "true")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_unit_test")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "rk_test_unit_test")

def test_restricted_sandbox_key_accepted(test_config):
    import stripe
    assert isinstance(billing.stripe_sdk(), stripe.StripeClient)

@pytest.mark.parametrize("key", ["sk_live_unit_test", "rk_live_unit_test", "invalid"])
def test_non_test_key_rejected(test_config, monkeypatch, key):
    monkeypatch.setenv("STRIPE_SECRET_KEY", key)
    with pytest.raises(HTTPException) as e:
        billing.stripe_sdk()
    assert e.value.status_code == 503

def test_staging_rejects_live_mode(test_config, monkeypatch):
    monkeypatch.setenv("PRUVS_STRIPE_MODE", "live")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "rk_live_unit_test")
    with pytest.raises(HTTPException) as e:
        billing.stripe_sdk()
    assert e.value.status_code == 503

def test_missing_webhook_secret_rejected(test_config, monkeypatch):
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET")
    with pytest.raises(HTTPException) as e:
        billing.stripe_sdk()
    assert e.value.status_code == 503

def test_disabled_stripe_rejected(test_config, monkeypatch):
    monkeypatch.setenv("PRUVS_STRIPE_ENABLED", "false")
    with pytest.raises(HTTPException) as e:
        billing.stripe_sdk()
    assert e.value.status_code == 503


@pytest.mark.parametrize('mode,key,accepted', [
    ('live', 'rk_live_example', True),
    ('live', 'rk_test_example', False),
    ('test', 'rk_test_example', False),
    (None, 'rk_test_example', False),
])
def test_production_read_only_probe_requires_live_credentials(monkeypatch, mode, key, accepted):
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_PRODUCTION', 'true')
    monkeypatch.setenv('PRUVS_PLATFORM_COMBINED_STAGING', 'false')
    monkeypatch.setenv('PRUVS_STRIPE_ENABLED', 'false')
    monkeypatch.setenv('STRIPE_SECRET_KEY', key)
    monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', 'whsec_example')
    if mode is None:
        monkeypatch.delenv('PRUVS_STRIPE_MODE', raising=False)
    else:
        monkeypatch.setenv('PRUVS_STRIPE_MODE', mode)
    if accepted:
        assert billing.stripe_sdk(require_enabled=False) is not None
    else:
        with pytest.raises(HTTPException, match='503'):
            billing.stripe_sdk(require_enabled=False)
    with pytest.raises(HTTPException, match='503'):
        billing.stripe_sdk()
