-- Preserve monthly widget quota records after permanently deleting an archived campaign.
ALTER TABLE merchant_campaign_widget_usage_v0727
    ALTER COLUMN promotion_id DROP NOT NULL;
CREATE TABLE merchant_campaign_usage_nullable_v0730 (
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
