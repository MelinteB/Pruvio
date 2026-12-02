-- Per-user AI creative direction, edit examples and campaign widget allowance.
CREATE TABLE merchant_campaign_ai_profiles_v0727 (
    staff_id VARCHAR(36) PRIMARY KEY REFERENCES merchant_staff(id),
    script TEXT NOT NULL DEFAULT '',
    updated_by_staff_id VARCHAR(36) REFERENCES merchant_staff(id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE merchant_campaign_ai_edits_v0727 (
    id VARCHAR(36) PRIMARY KEY,
    staff_id VARCHAR(36) NOT NULL REFERENCES merchant_staff(id),
    generated_headline VARCHAR(100) NOT NULL,
    edited_headline VARCHAR(100) NOT NULL,
    generated_message VARCHAR(500) NOT NULL,
    edited_message VARCHAR(500) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_campaign_ai_edits_v0727_staff_created
    ON merchant_campaign_ai_edits_v0727(staff_id, created_at);
CREATE TABLE merchant_campaign_widget_usage_v0727 (
    id VARCHAR(36) PRIMARY KEY,
    staff_id VARCHAR(36) NOT NULL REFERENCES merchant_staff(id),
    merchant_id VARCHAR(36) NOT NULL REFERENCES merchants(id),
    promotion_id VARCHAR(36) NOT NULL UNIQUE REFERENCES loyalty_promotions(id),
    month_key VARCHAR(7) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_campaign_widget_usage_v0727_merchant_month
    ON merchant_campaign_widget_usage_v0727(merchant_id, month_key);
