-- Additive foundation only. No account promotion, backfill, or price mutation.
CREATE TABLE platform_admin_grants (
    staff_id VARCHAR(36) PRIMARY KEY REFERENCES merchant_staff(id),
    verified_email VARCHAR(255) NOT NULL,
    email_verified_at TIMESTAMPTZ NOT NULL,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    granted_by_staff_id VARCHAR(36) REFERENCES merchant_staff(id),
    revoked_at TIMESTAMPTZ,
    auth_version INTEGER NOT NULL DEFAULT 1 CHECK (auth_version > 0)
);
CREATE TABLE platform_admin_guard (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
INSERT INTO platform_admin_guard(id) VALUES (1);
CREATE TABLE platform_admin_audit (
    id VARCHAR(36) PRIMARY KEY,
    actor_staff_id VARCHAR(36) REFERENCES merchant_staff(id),
    action VARCHAR(64) NOT NULL,
    target_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE platform_ai_script_versions (
    id VARCHAR(36) PRIMARY KEY,
    language VARCHAR(2) NOT NULL CHECK (language IN ('en', 'ro')),
    script TEXT NOT NULL CHECK (length(trim(script)) BETWEEN 1 AND 4000),
    created_by_staff_id VARCHAR(36) NOT NULL REFERENCES merchant_staff(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(language, id)
);
CREATE TABLE platform_ai_script_publications (
    language VARCHAR(2) PRIMARY KEY CHECK (language IN ('en', 'ro')),
    version_id VARCHAR(36) NOT NULL,
    published_by_staff_id VARCHAR(36) NOT NULL REFERENCES merchant_staff(id),
    published_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(language, version_id) REFERENCES platform_ai_script_versions(language, id)
);
