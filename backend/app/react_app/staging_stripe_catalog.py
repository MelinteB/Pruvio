"""Bind explicitly configured sandbox prices to the isolated staging catalogs.

Never create Stripe products, reprice subscriptions, or overwrite custom plans.
Checkout stays unavailable if key/account, schema, price or portal checks fail.
"""
import logging
import os
from datetime import datetime

log = logging.getLogger('pruvs.staging.stripe')
_state = {'core': False, 'business': False}
_core_blocked_prices = set()
_core_portal_id = None
_core_diagnostic = 'not_checked'


def core_diagnostic():
    return _core_diagnostic


def core_portal_id():
    return _core_portal_id


def core_offer_ready(key, price_id):
    return bool(price_id) and (not stage_mode() or (key,price_id) not in _core_blocked_prices)


def mark_core_price_verified(key, price_id):
    _core_blocked_prices.discard((key,price_id))


def stage_mode():
    return os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').strip().lower() == 'true'


def ready(application):
    return not stage_mode() or _state.get(application,False)


def read(obj,key,default=None):
    if obj is None:
        return default
    return obj.get(key,default) if hasattr(obj,'get') else getattr(obj,key,default)


def verify_price(stripe, price_id, application, key, amount, interval='month', interval_count=1, currency='ron', *, live=False):
    if not price_id.startswith('price_'):
        raise ValueError('Missing configured Stripe price')
    price=stripe.v1.prices.retrieve(price_id, {'expand':['product']})
    product=read(price,'product')
    recurring=read(price,'recurring')
    metadata=read(product,'metadata',{})
    if (read(price,'id')!=price_id or read(price,'livemode') is not live
            or read(price,'active') is not True or read(price,'type')!='recurring'
            or read(price,'currency')!=currency or read(price,'unit_amount')!=amount
            or read(price,'tax_behavior')!='inclusive'
            or read(recurring,'interval')!=interval or read(recurring,'interval_count')!=interval_count
            or read(product,'active') is not True or read(product,'livemode') is not live
            or read(metadata,'pruvs_app')!=application or read(metadata,'pruvs_plan')!=key):
        raise ValueError('Stripe catalog verification failed')
    return read(product,'id')


def verify_portal(stripe, env_key):
    config_id=os.getenv(env_key,'').strip()
    if not config_id.startswith('bpc_'):
        raise ValueError('Portal not configured')
    config=stripe.v1.billing_portal.configurations.retrieve(config_id)
    if read(config,'id')!=config_id or read(config,'livemode') is not False or read(config,'active') is not True:
        raise ValueError('Sandbox portal verification failed')


def resolve_core_portal(stripe):
    """Recover only the existing, uniquely identified Core sandbox portal."""
    from urllib.parse import urlparse
    expected_host='pruvs-core-staging.onrender.com'
    def valid(config):
        url=urlparse(read(config,'default_return_url') or '')
        features=read(config,'features',{})
        return (read(config,'livemode') is False and read(config,'active') is True
                and url.scheme=='https' and url.hostname==expected_host
                and url.path.rstrip('/')=='/account'
                and read(read(features,'subscription_update',{}),'enabled') is False
                and read(read(features,'payment_method_update',{}),'enabled') is True
                and read(read(features,'subscription_cancel',{}),'mode')=='at_period_end')
    configured=os.getenv('STRIPE_PORTAL_CONFIG_ID','').strip()
    if configured.startswith('bpc_'):
        try:
            candidate=stripe.v1.billing_portal.configurations.retrieve(configured)
            if read(candidate,'id')==configured and valid(candidate):
                return configured
        except Exception:
            pass
    # Never use the default portal or the Business portal by accident.
    # This lookup does not create or update any Stripe resource.
    page=stripe.v1.billing_portal.configurations.list({'active':True,'limit':100})
    candidates=[read(p,'id') for p in (read(page,'data',[]) or [])
                if read(p,'name')=='Pruvs staging billing portal' and valid(p)]
    if read(page,'has_more') or len(candidates)!=1 or not candidates[0]:
        raise ValueError('Core portal not uniquely verified')
    log.warning('Sandbox Core recovered the verified dedicated portal; check STRIPE_PORTAL_CONFIG_ID in the environment group')
    return candidates[0]


def bootstrap(core_db, business_db):
    global _core_portal_id, _core_diagnostic
    if not stage_mode():
        return
    _core_portal_id=None
    _core_diagnostic='configuration_pending'
    _state.update(core=False,business=False)
    _core_blocked_prices.clear()
    if os.getenv('PRUVS_STRIPE_MODE','').strip().lower()!='test' or os.getenv('STRIPE_TAX_POLICY','')!='not_registered':
        log.warning('Sandbox catalog sync skipped: explicit test mode and tax policy required')
        return
    from app.react_app.billing import stripe_sdk
    from app.models.pruvs_billing import PruvsPlanConfig
    from app.react_app.plan_catalog import migrate_verified_legacy_core_catalog
    from business.billing import DEFAULTS as BUSINESS, billing_schema_ready
    from business.billing_models import BusinessBillingPlan
    try:
        # Restrict startup network wait and avoid automatic retries.
        import stripe
        stripe_sdk(require_enabled=False)  # validates local key prefix and mode
        key=os.environ['STRIPE_SECRET_KEY']
        http_client=stripe.RequestsClient(timeout=8)
        client=stripe.StripeClient(key,stripe_version='2026-11-18.endive',max_network_retries=0,http_client=http_client)
        if read(client.v1.balance.retrieve(),'livemode') is not False:
            raise ValueError('Not a sandbox balance')
    except Exception as exc:
        _core_diagnostic='sandbox_connection_failed'
        log.warning('Sandbox catalog connection unavailable (%s); checkout disabled',type(exc).__name__)
        return
    try:
        _core_diagnostic='portal_verification_failed'
        _core_portal_id=resolve_core_portal(client)
        _core_diagnostic='price_verification_pending'
        migrate_verified_legacy_core_catalog(core_db,client)
        rows=[]
        for key,env in [('plus','STRIPE_CORE_PLUS_PRICE_ID'),('business','STRIPE_CORE_PRO_PRICE_ID')]:
            row=core_db.query(PruvsPlanConfig).filter_by(key=key).with_for_update().first()
            if not row:
                log.warning('Sandbox Core %s plan missing; save plan in Admin',key)
                continue
            # Existing verified prices take priority. Explicitly configured sandbox
            # IDs can repair a legacy mapping only if ALL billing terms and product
            # ownership match the current offer. Never overwrite admin plan values
            # or change an existing subscription.
            candidates=list(dict.fromkeys(filter(None,(row.stripe_price_id,os.getenv(env,'').strip()))))
            verified=None
            for candidate in candidates:
                try:
                    product_id=verify_price(client,candidate,'core',key,row.price_minor,row.interval,row.interval_count,row.currency)
                    verified=(candidate,product_id)
                    break
                except Exception:
                    _core_blocked_prices.add((key,candidate))
            if verified is None:
                log.warning('Sandbox Core %s price unavailable: amount=%s currency=%s interval=%s count=%s; verify or attach correct price in Admin',
                            key,row.price_minor,row.currency,row.interval,row.interval_count)
                continue
            price_id,product_id=verified
            mark_core_price_verified(key,price_id)
            rows.append((row,price_id,product_id))
        for row,price_id,product_id in rows:
            if row.stripe_price_id!=price_id or row.stripe_product_id!=product_id:
                row.stripe_price_id=price_id
                row.stripe_product_id=product_id
                row.version=(row.version or 0)+1
                row.updated_at=datetime.utcnow()
        core_db.commit()
        _state['core']=True
        _core_diagnostic='ready' if len(rows)==2 else 'some_prices_unavailable'
        log.warning('Sandbox Core catalog verified: %s paid plans attached',len(rows))
    except Exception as exc:
        core_db.rollback()
        log.warning('Sandbox Core catalog blocked: %s (%s); checkout disabled',_core_diagnostic,type(exc).__name__)
    try:
        if not billing_schema_ready(business_db):
            raise ValueError('Business billing schema unavailable')
        if not os.getenv('STRIPE_BUSINESS_WEBHOOK_SECRET','').startswith('whsec_'):
            raise ValueError('Business webhook not configured')
        verify_portal(client,'STRIPE_BUSINESS_PORTAL_CONFIG_ID')
        from business.billing import plan_dict
        rows=[]
        for key,env in [('starter','STRIPE_BUSINESS_STARTER_PRICE_ID'),('growth','STRIPE_BUSINESS_GROWTH_PRICE_ID'),('enterprise','STRIPE_BUSINESS_ENTERPRISE_PRICE_ID')]:
            values=BUSINESS[key]
            row=business_db.query(BusinessBillingPlan).filter_by(key=key).with_for_update().first()
            offer=plan_dict(business_db,key)
            price_id=row.stripe_price_id if row else os.getenv(env,'').strip()
            if not price_id:
                continue
            verify_price(client,price_id,'business',key,offer['price_minor'],offer['interval'],offer['interval_count'])
            rows.append((key,row,price_id,values))
        for key,row,price_id,values in rows:
            if row is None:
                business_db.add(BusinessBillingPlan(key=key,currency='ron',stripe_price_id=price_id,version=1,**values))
        business_db.commit()
        _state['business']=True
        log.warning('Sandbox Business catalog verified: %s paid plans attached',len(rows))
    except Exception as exc:
        business_db.rollback()
        log.warning('Sandbox Business catalog blocked (%s); checkout disabled',type(exc).__name__)
