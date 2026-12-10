-- Merchant SaaS billing, not merchant payment processing or loyalty balances.
CREATE TABLE merchant_billing_plans (
 key VARCHAR(24) PRIMARY KEY, name VARCHAR(60) NOT NULL, price_minor INTEGER NOT NULL,
 currency VARCHAR(3) NOT NULL DEFAULT 'ron', locations INTEGER NOT NULL, staff INTEGER NOT NULL,
 programs INTEGER NOT NULL, ai_credits INTEGER NOT NULL, description TEXT NOT NULL,
 stripe_price_id VARCHAR(128) UNIQUE, version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE merchant_billing_accounts (
 merchant_id VARCHAR(36) PRIMARY KEY REFERENCES merchants(id), customer_id VARCHAR(128) UNIQUE,
 subscription_id VARCHAR(128) UNIQUE, price_id VARCHAR(128), plan VARCHAR(24),
 status VARCHAR(32) NOT NULL DEFAULT 'none', paid_through TIMESTAMPTZ,
 cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE, updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE merchant_billing_checkouts (
 session_id VARCHAR(160) PRIMARY KEY, merchant_id VARCHAR(36) NOT NULL REFERENCES merchants(id),
 staff_id VARCHAR(36) NOT NULL REFERENCES merchant_staff(id), customer_id VARCHAR(128) NOT NULL,
 price_id VARCHAR(128) NOT NULL, plan VARCHAR(24) NOT NULL, subscription_id VARCHAR(128) UNIQUE,
 state VARCHAR(20) NOT NULL DEFAULT 'open', created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_merchant_billing_checkouts_merchant_id ON merchant_billing_checkouts(merchant_id);
CREATE TABLE merchant_billing_events (
 event_id VARCHAR(160) PRIMARY KEY, event_type VARCHAR(100) NOT NULL,
 processed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE merchant_billing_invoices (
 invoice_id VARCHAR(128) PRIMARY KEY, merchant_id VARCHAR(36) NOT NULL REFERENCES merchants(id),
 subscription_id VARCHAR(128) NOT NULL, plan VARCHAR(24) NOT NULL, amount_paid INTEGER NOT NULL,
 currency VARCHAR(3) NOT NULL, paid_at TIMESTAMPTZ NOT NULL, hosted_invoice_url TEXT,
 stripe_balance_ids_json TEXT, settlement_currency VARCHAR(3), stripe_fee_minor INTEGER, stripe_net_minor INTEGER,
 reconciliation_status VARCHAR(32) NOT NULL DEFAULT 'pending', fiscal_status VARCHAR(32) NOT NULL DEFAULT 'not_configured'
);
CREATE INDEX ix_merchant_billing_invoices_merchant_id ON merchant_billing_invoices(merchant_id);
CREATE TABLE merchant_billing_email_outbox (
 id VARCHAR(160) PRIMARY KEY, invoice_id VARCHAR(128) NOT NULL REFERENCES merchant_billing_invoices(invoice_id),
 recipient VARCHAR(320) NOT NULL, recipient_role VARCHAR(20) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0, sent_at TIMESTAMPTZ
);
