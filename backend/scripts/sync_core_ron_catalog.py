"""Bind the approved Core RON offers after verifying live Stripe and legacy rows."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.react_app.plan_catalog import DEFAULTS, FEATURES, PLAN_NAMES, RO_DESCRIPTIONS, RO_FEATURES
from app.react_app.staging_stripe_catalog import verify_price


LEGACY = {
    'free': (0, 2, 1),
    'plus': (299, 10, 5),
    'business': (599, 20, 10),
}
PRICE_ENV = {'plus': 'STRIPE_CORE_PLUS_PRICE_ID', 'business': 'STRIPE_CORE_PRO_PRICE_ID'}


def run():
    if os.getenv('PRUVS_CORE_RON_CATALOG_MIGRATION') != 'approved':
        return
    if (os.getenv('APP_ENV') != 'production'
            or os.getenv('PRUVS_PLATFORM_COMBINED_STAGING', '').lower() == 'true'
            or os.getenv('PRUVS_STRIPE_MODE') != 'live'
            or os.getenv('STRIPE_TAX_POLICY') != 'not_registered'):
        raise RuntimeError('Core live RON catalog requires the approved production configuration')
    key = os.getenv('STRIPE_SECRET_KEY', '')
    if not key.startswith(('sk_live_', 'rk_live_')):
        raise RuntimeError('Core live RON catalog requires a live Stripe server credential')

    import stripe
    client = stripe.StripeClient(
        key, stripe_version='2026-11-18.endive', max_network_retries=0,
        http_client=stripe.RequestsClient(timeout=8),
    )
    offers = {}
    for plan, env in PRICE_ENV.items():
        price_id = os.getenv(env, '').strip()
        product_id = verify_price(client, price_id, 'core', plan,
                                  DEFAULTS[plan]['price_minor'], 'month', 1, 'ron', live=True)
        offers[plan] = (price_id, product_id)

    url = os.getenv('CORE_MIGRATION_DATABASE_URL') or os.environ['DATABASE_URL']
    url = url.replace('postgresql+psycopg://', 'postgresql://', 1)
    with psycopg.connect(url, autocommit=True) as conn, conn.transaction():
        if conn.execute('SELECT current_database()').fetchone()[0] != 'pruvio':
            raise RuntimeError('Core catalog migration requires the production Core database')
        conn.execute("SET LOCAL search_path TO public, pg_catalog")
        conn.execute("SET LOCAL lock_timeout TO '5s'")
        conn.execute("SET LOCAL statement_timeout TO '30s'")
        if not conn.execute('SELECT pg_try_advisory_xact_lock(76114621, 7199)').fetchone()[0]:
            raise RuntimeError('Another Core catalog migration is running')
        rows = conn.execute('SELECT key, price_minor, currency, interval, interval_count, '
                            'ocr_allowance, expense_reports, stripe_price_id, stripe_product_id, '
                            'features_json FROM pruvs_plan_catalog ORDER BY key FOR UPDATE').fetchall()
        if len(rows) != 3 or {row[0] for row in rows} != set(LEGACY):
            raise RuntimeError('Core catalog changed; review its current plans')
        if all(isinstance(json.loads(row[9] or '[]'), dict)
               and json.loads(row[9] or '[]').get('ron_catalog_20261207') for row in rows):
            return
        for row in rows:
            plan, amount, currency, interval, count, scans, reports, price, product, features = row
            if ((amount, scans, reports) != LEGACY[plan] or currency != 'eur'
                    or interval != 'month' or count != 1 or price or product
                    or json.loads(features or '[]') != FEATURES):
                raise RuntimeError('Core catalog was customized; review before changing ' + plan)
        if conn.execute('SELECT EXISTS(SELECT 1 FROM pruvs_stripe_accounts WHERE subscription_id IS NOT NULL)').fetchone()[0]:
            raise RuntimeError('Existing Core subscriptions require individual plan review')
        if conn.execute('SELECT EXISTS(SELECT 1 FROM pruvs_stripe_checkouts)').fetchone()[0]:
            raise RuntimeError('Historic Core checkout requires review')
        if conn.execute('SELECT EXISTS(SELECT 1 FROM pruvs_checkout_attempts)').fetchone()[0]:
            raise RuntimeError('Existing Core checkout attempt requires review')
        for plan in LEGACY:
            offer = DEFAULTS[plan]
            price_id, product_id = offers.get(plan, (None, None))
            content = {'name': PLAN_NAMES[plan], 'name_ro': PLAN_NAMES[plan],
                       'description_ro': RO_DESCRIPTIONS[plan],
                       'features': FEATURES, 'features_ro': RO_FEATURES,
                       'ron_catalog_20261207': True}
            conn.execute('UPDATE pruvs_plan_catalog SET price_minor=%s, currency=%s, '
                         'ocr_allowance=%s, expense_reports=%s, description=%s, '
                         'features_json=%s, stripe_price_id=%s, stripe_product_id=%s, '
                         'version=version+1, updated_at=%s WHERE key=%s',
                         (offer['price_minor'], 'ron', offer['ocr_allowance'],
                          offer['expense_reports'], offer['description'],
                          json.dumps(content, ensure_ascii=False), price_id, product_id,
                          datetime.utcnow(), plan))
    print('Approved Core RON catalog verified and committed.', flush=True)
