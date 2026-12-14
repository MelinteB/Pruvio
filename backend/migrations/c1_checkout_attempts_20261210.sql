CREATE TABLE IF NOT EXISTS pruvs_checkout_attempts (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    attempt_key VARCHAR(64) NOT NULL UNIQUE,
    request_json TEXT NOT NULL,
    mode VARCHAR(8) NOT NULL,
    session_id VARCHAR(160),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
