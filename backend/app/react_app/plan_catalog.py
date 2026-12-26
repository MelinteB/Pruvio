"""Database-backed plan entitlements and admin validation.

Stripe Prices are immutable: changing billing amount/period unpublishes the
current purchasable price, but leaves existing Stripe subscriptions untouched.
"""
import json
from decimal import Decimal, InvalidOperation
from datetime import datetime
from fastapi import HTTPException
from app.models.pruvs_billing import PruvsPlanConfig

DEFAULTS = {
    'free': {'price_minor': 0, 'ocr_allowance': 2, 'expense_reports': 1,
             'description': 'Essential receipt scanning, bill splitting and expense tracking. 2 receipt scans and 1 expense report per month.'},
    'plus': {'price_minor': 1999, 'ocr_allowance': 15, 'expense_reports': 10,
             'description': 'Personal expense management for everyday purchases and travel. 15 receipt scans and 10 expense reports per month.'},
    'business': {'price_minor': 3999, 'ocr_allowance': 45, 'expense_reports': 25,
                 'description': 'Pro expense management for frequent users and professionals. 45 receipt scans and 25 expense reports per month.'},
}
PLAN_NAMES = {'free': 'Free', 'plus': 'Plus', 'business': 'Pro'}
# Preserve the legacy Core key for existing entitlement and Stripe records.
DEFAULT_CURRENCY = 'ron'

FEATURES = ['Split bill and settlement history', 'Receipt history and corrections',
            'Expense tracking and reporting', 'Company and trip profiles',
            'Notifications and shared bills']


# Preserve stable internal keys, with separate customer-facing text per locale.
RO_DESCRIPTIONS = {
    'free':'Scanarea bonurilor, împărțirea notei și gestionarea cheltuielilor. Include 2 scanări și 1 raport de cheltuieli pe lună.',
    'plus':'Gestionarea cheltuielilor zilnice și de călătorie. Include 15 scanări și 10 rapoarte de cheltuieli pe lună.',
    'business':'Gestionarea avansată a cheltuielilor pentru utilizatori frecvenți și profesioniști. Include 45 de scanări și 25 de rapoarte pe lună.',
}
RO_FEATURES = ['Împărțirea notei și istoricul decontărilor','Istoricul și corectarea bonurilor',
               'Gestionarea cheltuielilor și rapoarte','Profiluri de companie și călătorie',
               'Notificări și note partajate']

def localized_content(row, key):
    # Existing rows contain a list; extended rows contain a versioned object.
    raw=json.loads(row.features_json or '[]') if row else FEATURES
    if isinstance(raw,dict):
        return {'name':raw.get('name',PLAN_NAMES[key]),'name_ro':raw.get('name_ro',PLAN_NAMES[key]),
                'description_ro':raw.get('description_ro',''),
                'features':raw.get('features',[]),'features_ro':raw.get('features_ro',[])}
    default_desc=not row or row.description==DEFAULTS[key]['description']
    return {'name':PLAN_NAMES[key],'name_ro':PLAN_NAMES[key],
            'description_ro':RO_DESCRIPTIONS[key] if default_desc else '',
            'features':raw,'features_ro':RO_FEATURES if raw==FEATURES else []}

def as_dict(row, key):
    if row is None:
        d = dict(DEFAULTS[key])
        d.update(key=key, currency=DEFAULT_CURRENCY, interval='month', interval_count=1,
                 stripe_price_id=None, stripe_product_id=None, version=0,
                 features=FEATURES)
    else:
        d = {'key': key, 'price_minor': row.price_minor, 'currency': row.currency,
             'interval': row.interval, 'interval_count': row.interval_count,
             'ocr_allowance': row.ocr_allowance, 'expense_reports': row.expense_reports,
             'description': row.description, 'version': row.version,
             'stripe_price_id': row.stripe_price_id, 'stripe_product_id': row.stripe_product_id,
             'features': []}
    d.update(localized_content(row,key))
    d['price_eur'] = f"{d['price_minor'] / 100:.2f}" if d['currency'] == 'eur' else None
    d['price_display'] = f"{d['price_minor'] / 100:.2f} {d['currency'].upper()}"
    from app.react_app.staging_stripe_catalog import core_offer_ready
    d['stripe_ready'] = core_offer_ready(key,d.get('stripe_price_id'))
    return d


def member_plan_copy(plans):
    """Keep the live quota cards authoritative without rewriting admin settings."""
    result = {}
    for key, plan in plans.items():
        item = result[key] = dict(plan)
        default = DEFAULTS.get(key)
        if not default:
            continue
        if (item.get('ocr_allowance') == default['ocr_allowance']
                and item.get('expense_reports') == default['expense_reports']
                and item.get('interval') == 'month' and item.get('interval_count') == 1):
            continue
        for field, text in [('description', default['description']), ('description_ro', RO_DESCRIPTIONS[key])]:
            if (item.get(field) or '').strip() == text:
                item[field] = text.split('. ', 1)[0] + '.'
    return result


def plan_catalog(db):
    rows = {r.key: r for r in db.query(PruvsPlanConfig).all()}
    return {key: as_dict(rows.get(key), key) for key in DEFAULTS}


def get_plan(db, key):
    if key not in DEFAULTS:
        raise HTTPException(422, 'Unknown subscription plan.')
    return as_dict(db.get(PruvsPlanConfig, key), key)


def _minor(raw):
    try:
        amount = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise HTTPException(422, 'Enter a valid non-negative amount.')
    if not amount.is_finite() or amount < 0 or amount > 100000 or amount.as_tuple().exponent < -2:
        raise HTTPException(422, 'Enter a price with no more than two decimals.')
    return int(amount * 100)


def _count(raw, label, max_value):
    if isinstance(raw, bool):
        raise HTTPException(422, f'{label} must be an integer.')
    try:
        value = int(str(raw))
    except (ValueError, TypeError):
        raise HTTPException(422, f'{label} must be an integer.')
    if str(value) != str(raw) or value < 0 or value > max_value:
        raise HTTPException(422, f'{label} must be between 0 and {max_value}.')
    return value


def update_plan(db, key, body, admin_id):
    if key not in DEFAULTS:
        raise HTTPException(404, 'Plan not found.')
    if not isinstance(body, dict):
        raise HTTPException(422, 'Invalid plan configuration.')
    if 'version' not in body:
        raise HTTPException(422, 'Plan version required to prevent conflicting updates.')
    existing = db.query(PruvsPlanConfig).filter_by(key=key).with_for_update().first()
    previous = as_dict(existing, key)
    if int(body['version']) != previous['version']:
        raise HTTPException(409, 'Plan was changed by another administrator. Refresh and retry.')
    minor = _minor(body.get('price', previous['price_minor'] / 100))
    currency = str(body.get('currency', previous['currency'])).lower().strip()
    interval = str(body.get('interval', previous['interval'])).lower().strip()
    interval_count = _count(body.get('interval_count', previous['interval_count']), 'Billing interval count', 12)
    if interval not in ('month', 'year') or not 1 <= interval_count <= (12 if interval == 'month' else 3):
        raise HTTPException(422, 'Choose 1–12 months or 1–3 years per billing period.')
    if currency not in ('ron', 'eur'):
        raise HTTPException(422, 'Choose RON or EUR.')
    if key == 'free' and minor != 0:
        raise HTTPException(422, 'The Free plan must remain free.')
    if key != 'free' and minor < 50:
        raise HTTPException(422, 'Paid plans must be at least 0.50 in the selected currency.')
    ocr = _count(body.get('ocr_allowance', previous['ocr_allowance']), 'OCR allowance', 100000)
    reports = _count(body.get('expense_reports', previous['expense_reports']), 'Expense reports', 100000)
    description = str(body.get('description', previous['description'])).strip()
    if not description or len(description) > 400:
        raise HTTPException(422, 'Description must contain 1–400 characters.')
    features = body.get('features', previous['features'])
    if not isinstance(features, list) or len(features) > 30 or any(not isinstance(x,str) or not x.strip() or len(x)>150 for x in features):
        raise HTTPException(422, 'Provide up to 30 valid feature labels.')
    if existing is None:
        existing = PruvsPlanConfig(key=key, price_minor=minor,
                                   ocr_allowance=ocr, expense_reports=reports)
        db.add(existing)
    changing_price = (minor != previous['price_minor'] or currency != previous['currency'] or
                      interval != previous['interval'] or interval_count != previous['interval_count'])
    existing.price_minor = minor
    existing.currency = currency
    existing.interval = interval
    existing.interval_count = interval_count
    existing.ocr_allowance = ocr
    existing.expense_reports = reports
    existing.description = description
    def local_text(field, maximum):
        value=str(body.get(field, previous[field])).strip()
        if not value or len(value)>maximum:
            raise HTTPException(422,'Provide the subscription text in both languages.')
        return value
    features_ro=body.get('features_ro',previous['features_ro'])
    if not isinstance(features_ro,list) or len(features_ro)>30 or any(not isinstance(x,str) or not x.strip() or len(x)>150 for x in features_ro):
        raise HTTPException(422,'Provide up to 30 valid Romanian feature labels.')
    # Require explicit Romanian text when changing it through the extended editor,
    # but preserve legacy API clients that do not send localized fields.
    localized={'name':local_text('name',60),'name_ro':local_text('name_ro',60),
               'description_ro':local_text('description_ro',400) if 'description_ro' in body else previous['description_ro'],
               'features':features,'features_ro':features_ro}
    from app.react_app.staging_stripe_catalog import stage_mode
    prior_content=json.loads(existing.features_json or '[]')
    # Explicit admin edits from this release onward supersede the legacy migration.
    if stage_mode() or (isinstance(prior_content,dict) and prior_content.get('ron_catalog_20261207')):
        localized['ron_catalog_20261207']=True
    existing.features_json = json.dumps(localized,ensure_ascii=False)
    existing.updated_at = datetime.utcnow()
    existing.updated_by = admin_id
    existing.version = previous['version'] + 1
    if changing_price:
        existing.stripe_price_id = None  # publish new immutable Stripe Price explicitly
    db.commit()
    return get_plan(db, key)



def seed_staging_core_catalog(db):
    """Populate missing plans and replace only unpublished legacy defaults.

    Called only by the isolated staging entry point after database verification.
    Never overwrite an administrator-customized row or an attached Stripe price.
    """
    legacy = {'free': (0, 3, 1), 'plus': (299, 50, 10), 'business': (599, 75, 25)}
    for key, values in DEFAULTS.items():
        row = db.query(PruvsPlanConfig).filter_by(key=key).with_for_update().first()
        if row is not None:
            current = (row.price_minor, row.ocr_allowance, row.expense_reports)
            if (row.stripe_price_id or row.stripe_product_id or row.updated_by is not None
                    or row.currency != 'eur' or row.interval != 'month'
                    or row.interval_count != 1 or current != legacy[key]):
                continue
        else:
            row = PruvsPlanConfig(key=key, version=0)
            db.add(row)
        row.price_minor = values['price_minor']
        row.currency = DEFAULT_CURRENCY
        row.interval = 'month'
        row.interval_count = 1
        row.ocr_allowance = values['ocr_allowance']
        row.expense_reports = values['expense_reports']
        row.description = values['description']
        row.features_json = json.dumps(FEATURES)
        row.version = (row.version or 0) + 1
        row.updated_at = datetime.utcnow()
    db.commit()



def migrate_verified_legacy_core_catalog(db, stripe):
    """One-time, staging-only conversion of the exact old EUR offers.

    The approved RON amounts must match both real sandbox prices before any
    write. Never reprice Stripe subscriptions or overwrite post-migration
    administrator edits. Existing local subscriptions block the migration.
    """
    import os
    import logging
    from app.react_app.staging_stripe_catalog import stage_mode, verify_price, read
    from app.models.pruvs_billing import PruvsStripeAccount, PruvsStripeCheckout
    if not stage_mode() or os.getenv('PRUVS_STRIPE_MODE','').lower()!='test' or os.getenv('STRIPE_TAX_POLICY')!='not_registered':
        return []
    if read(stripe.v1.balance.retrieve(),'livemode') is not False:
        raise ValueError('Legacy catalog conversion requires sandbox')
    legacy={'free':0,'plus':299,'business':599}
    rows=db.query(PruvsPlanConfig).order_by(PruvsPlanConfig.key).with_for_update().all()
    eligible=[]
    for row in rows:
        if row.key not in legacy:
            continue
        raw=json.loads(row.features_json or '[]')
        if isinstance(raw,dict) and raw.get('ron_catalog_20261207'):
            continue
        if row.currency=='eur' and row.price_minor==legacy[row.key] and row.interval=='month' and row.interval_count==1:
            eligible.append(row)
    if not eligible:
        return []
    if db.query(PruvsStripeAccount).filter(PruvsStripeAccount.subscription_id.isnot(None)).first():
        logging.getLogger('pruvs.staging.stripe').warning('Legacy Core catalog conversion skipped: existing linked Stripe subscription requires admin review')
        return []
    mappings={}
    for key,env in [('plus','STRIPE_CORE_PLUS_PRICE_ID'),('business','STRIPE_CORE_PRO_PRICE_ID')]:
        price_id=os.getenv(env,'').strip()
        product=verify_price(stripe,price_id,'core',key,DEFAULTS[key]['price_minor'],'month',1,'ron')
        mappings[key]=(price_id,product)
    changed=[]
    for row in eligible:
        if row.stripe_price_id and db.query(PruvsStripeCheckout).filter_by(price_id=row.stripe_price_id).first():
            logging.getLogger('pruvs.staging.stripe').warning('Legacy Core %s conversion skipped: historic checkout requires review',row.key)
            continue
        values=DEFAULTS[row.key]
        content=localized_content(row,row.key)
        content['description_ro']=RO_DESCRIPTIONS[row.key]
        content['ron_catalog_20261207']=True
        row.price_minor=values['price_minor']
        row.currency='ron'
        row.ocr_allowance=values['ocr_allowance']
        row.expense_reports=values['expense_reports']
        row.description=values['description']
        row.features_json=json.dumps(content,ensure_ascii=False)
        row.stripe_price_id,row.stripe_product_id=mappings.get(row.key,(None,None))
        row.version=(row.version or 0)+1
        row.updated_at=datetime.utcnow()
        changed.append(row.key)
    db.commit()
    if changed:
        logging.getLogger('pruvs.staging.stripe').warning('Approved legacy Core EUR catalog migrated to RON: %s',','.join(changed))
    return changed


def credit_costs(db):
    from app.models.pruvs_billing import PruvsCreditCostConfig
    row=db.get(PruvsCreditCostConfig,1)
    return {'ocr':row.ocr_pc if row else 2,
            'expense_report':row.report_pc if row else 5,
            'version':row.version if row else 0}


def update_credit_costs(db, body, admin_id):
    from app.models.pruvs_billing import PruvsCreditCostConfig
    row=db.query(PruvsCreditCostConfig).filter_by(id=1).with_for_update().first()
    before=credit_costs(db)
    if int(body.get('version',-1))!=before['version']:
        raise HTTPException(409,'PC prices were changed. Refresh and retry.')
    ocr=_count(body.get('ocr_pc',before['ocr']), 'OCR PC cost', 10000)
    reports=_count(body.get('report_pc',before['expense_report']), 'Report PC cost', 10000)
    if row is None:
        row=PruvsCreditCostConfig(id=1)
        db.add(row)
    row.ocr_pc=ocr
    row.report_pc=reports
    row.updated_by=admin_id
    row.version=before['version']+1
    db.commit()
    return credit_costs(db)
