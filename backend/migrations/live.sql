CREATE TABLE live_venues (
 id text PRIMARY KEY, name text NOT NULL, city text NOT NULL,
 lat double precision, lon double precision, categories text NOT NULL,
 status text NOT NULL, address text NOT NULL, notes text NOT NULL,
 radius integer NOT NULL DEFAULT 75, revision integer NOT NULL DEFAULT 1,
 merchant text NOT NULL DEFAULT '', instagram text NOT NULL DEFAULT '',
 CHECK (status <> 'active' OR (lat IS NOT NULL AND lon IS NOT NULL AND name <> ''))
);
CREATE INDEX live_geo ON live_venues(status,lat,lon);
CREATE TABLE live_presence (
 uid integer PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 token text UNIQUE NOT NULL, sid text NOT NULL,
 venue text NOT NULL REFERENCES live_venues(id), alias text NOT NULL,
 interests text NOT NULL, ig text NOT NULL, modes text NOT NULL,
 started bigint NOT NULL, expires bigint NOT NULL, away bigint
);
CREATE INDEX live_venue_idx ON live_presence(venue,expires);
CREATE TABLE live_actions (
 kind text NOT NULL, actor text NOT NULL, target text NOT NULL,
 note text NOT NULL, stamp bigint NOT NULL, PRIMARY KEY(kind,actor,target)
);
CREATE INDEX live_kind_time ON live_actions(kind,stamp);
