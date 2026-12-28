CREATE TABLE live_profiles (
 uid integer PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 revision text NOT NULL UNIQUE,
 status text NOT NULL CHECK (status IN ('pending','active','rejected')),
 phone text NOT NULL, birth text NOT NULL, nickname text NOT NULL,
 photo text NOT NULL, details text NOT NULL,
 consent_version text NOT NULL, consent_at bigint NOT NULL,
 reviewed_by text, reviewed_at bigint
);
CREATE INDEX live_review_queue ON live_profiles(status, consent_at);
