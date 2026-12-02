-- Signups (2026-12-02): an admin makes a single-use invite link (7 days), the friend asks for an account,
-- admin approves (the users row is created then) or rejects.  Only the token's sha256 is stored, like sessions.

CREATE TABLE signup_invites (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash  TEXT NOT NULL UNIQUE,
    note        TEXT,                                   -- who it's for (admins only)
    created_by  INTEGER NOT NULL REFERENCES users (id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ                             -- set when a request is made with it
);

CREATE TABLE signup_requests (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invite_id      INTEGER NOT NULL UNIQUE REFERENCES signup_invites (id),   -- one request per invite
    username       TEXT NOT NULL,
    password_hash  TEXT NOT NULL,                       -- argon2id, hashed at signup; never the password
    first_name     TEXT NOT NULL,
    last_name      TEXT NOT NULL,
    email          TEXT NOT NULL,
    ip             TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by     INTEGER REFERENCES users (id),
    decided_at     TIMESTAMPTZ,
    user_id        INTEGER REFERENCES users (id)        -- the account made on approval
);

-- Two people can't both be waiting for the same username.
CREATE UNIQUE INDEX signup_requests_pending_username ON signup_requests (lower(username)) WHERE status = 'pending';
