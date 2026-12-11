CREATE TABLE platform_admin_challenges (
    id VARCHAR(64) PRIMARY KEY,
    staff_id VARCHAR(36) NOT NULL UNIQUE REFERENCES merchant_staff(id),
    email VARCHAR(255) NOT NULL,
    password_version VARCHAR(64) NOT NULL,
    grant_version INTEGER NOT NULL CHECK (grant_version >= 0),
    code_digest VARCHAR(64) NOT NULL,
    expires_at BIGINT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5)
);
