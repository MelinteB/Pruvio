CREATE TABLE live_chats (
 id text PRIMARY KEY, pair_key text UNIQUE, venue text NOT NULL, owner_id integer NOT NULL,
 sandbox integer NOT NULL, title text NOT NULL, about text NOT NULL DEFAULT '', avatar text NOT NULL DEFAULT '',
 audience text NOT NULL, policy text NOT NULL, capacity integer NOT NULL, created bigint NOT NULL,
 until_at bigint, serial_no integer NOT NULL DEFAULT 0, touched bigint NOT NULL
);
CREATE INDEX live_discover ON live_chats(venue,sandbox,until_at);
CREATE TABLE live_members (
 chat text NOT NULL REFERENCES live_chats(id) ON DELETE CASCADE,
 uid integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 handle text NOT NULL UNIQUE, presence text NOT NULL, nickname text NOT NULL,
 state text NOT NULL, keep integer NOT NULL DEFAULT 0, first_no integer NOT NULL DEFAULT 1,
 delivered integer NOT NULL DEFAULT 0, seen integer NOT NULL DEFAULT 0, typing bigint NOT NULL DEFAULT 0,
 PRIMARY KEY(chat,uid)
);
CREATE INDEX live_memberships ON live_members(uid,state);
CREATE TABLE live_messages (
 chat text NOT NULL REFERENCES live_chats(id) ON DELETE CASCADE, num integer NOT NULL,
 author text NOT NULL, nonce text NOT NULL, kind text NOT NULL, body text NOT NULL,
 attachment text NOT NULL DEFAULT '', reply integer NOT NULL, stamp bigint NOT NULL,
 edited integer NOT NULL DEFAULT 0, reactions text NOT NULL DEFAULT '{}',
 PRIMARY KEY(chat,num), UNIQUE(chat,author,nonce)
);
CREATE TABLE live_flags (
 id text PRIMARY KEY, reporter integer NOT NULL, subject integer NOT NULL, chat text NOT NULL,
 category text NOT NULL, evidence text NOT NULL, reason text NOT NULL, stamp bigint NOT NULL,
 resolved integer NOT NULL DEFAULT 0
);
