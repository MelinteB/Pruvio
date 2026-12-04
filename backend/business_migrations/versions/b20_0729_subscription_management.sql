CREATE TABLE merchant_billing_plan_details (
 key VARCHAR(24) PRIMARY KEY REFERENCES merchant_billing_plans(key),
 name_ro VARCHAR(60) NOT NULL, description_ro TEXT NOT NULL,
 interval VARCHAR(12) NOT NULL DEFAULT 'month', interval_count INTEGER NOT NULL DEFAULT 1,
 features_en TEXT NOT NULL DEFAULT '[]', features_ro TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE merchant_billing_ai_usage (
 id VARCHAR(36) PRIMARY KEY, merchant_id VARCHAR(36) NOT NULL REFERENCES merchants(id),
 month_key VARCHAR(7) NOT NULL, kind VARCHAR(24) NOT NULL, credits INTEGER NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_merchant_billing_ai_usage_merchant_id ON merchant_billing_ai_usage(merchant_id);
