-- BloodConnect database schema. Runs unchanged on SQLite (local) and PostgreSQL (Render).
-- Ids are text made by the app (for example D0001). SQLite needs: PRAGMA foreign_keys = ON;

CREATE TABLE users (
    user_id       TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,                 -- never the plain password
    role          TEXT NOT NULL CHECK (role IN ('hospital', 'donor', 'admin')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- One row = one login. Only a hash of the cookie value is saved.
CREATE TABLE sessions (
    token_hash    TEXT PRIMARY KEY,
    user_id       TEXT NOT NULL REFERENCES users (user_id),
    expires_at    TEXT NOT NULL                  -- UTC, ISO format
);

CREATE TABLE hospitals (
    hospital_id   TEXT PRIMARY KEY,
    user_id       TEXT UNIQUE REFERENCES users (user_id),
    name          TEXT NOT NULL,
    node_id       TEXT NOT NULL                  -- node in astar/nodes.csv
);

CREATE TABLE donors (
    donor_id           TEXT PRIMARY KEY,
    user_id            TEXT UNIQUE REFERENCES users (user_id),  -- empty when there is no login (added by admin or seed)
    name               TEXT NOT NULL,
    phone              TEXT,                     -- API shows it masked until the donor accepts
    gender             TEXT CHECK (gender IN ('M', 'F')),
    blood_group        TEXT NOT NULL CHECK (blood_group IN ('O-','O+','A-','A+','B-','B+','AB-','AB+')),
    age                INTEGER,
    weight_kg          INTEGER,
    health_eligible    INTEGER NOT NULL DEFAULT 1 CHECK (health_eligible IN (0, 1)),
    district           TEXT,
    area               TEXT,
    node_id            TEXT,                     -- empty = location unknown
    last_donation_date DATE,                     -- empty = never donated
    total_donations    INTEGER NOT NULL DEFAULT 0,
    is_available       INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
    available_days     TEXT NOT NULL DEFAULT 'any_day' CHECK (available_days IN ('any_day', 'weekdays', 'weekends')),
    max_travel_km      INTEGER NOT NULL DEFAULT 10,
    reported_unreachable INTEGER NOT NULL DEFAULT 0 CHECK (reported_unreachable IN (0, 1)),
    has_second_phone   INTEGER NOT NULL DEFAULT 0 CHECK (has_second_phone IN (0, 1)),
    past_requests      INTEGER NOT NULL DEFAULT 0,
    past_accepted      INTEGER NOT NULL DEFAULT 0,
    willingness_score  REAL,                     -- from the ML model, saved when the donor is matched
    approval_status    TEXT NOT NULL DEFAULT 'pending' CHECK (approval_status IN ('pending', 'approved', 'rejected')),
    added_by           TEXT NOT NULL DEFAULT 'volunteer' CHECK (added_by IN ('volunteer', 'admin', 'seed'))
);

CREATE TABLE requests (
    request_id    TEXT PRIMARY KEY,
    hospital_id   TEXT NOT NULL REFERENCES hospitals (hospital_id),
    blood_group   TEXT NOT NULL CHECK (blood_group IN ('O-','O+','A-','A+','B-','B+','AB-','AB+')),
    units         INTEGER NOT NULL CHECK (units > 0),
    urgency       TEXT NOT NULL CHECK (urgency IN ('critical', 'urgent', 'normal')),
    needed_date   DATE NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open'
                  CHECK (status IN ('open', 'partly_matched', 'matched', 'fulfilled', 'cancelled')),
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- One row = one blood unit offered to one donor. Donation history is the rows with status 'donated'.
CREATE TABLE matches (
    match_id       TEXT PRIMARY KEY,
    request_id     TEXT NOT NULL REFERENCES requests (request_id),
    unit_no        INTEGER NOT NULL CHECK (unit_no > 0),
    donor_id       TEXT NOT NULL REFERENCES donors (donor_id),
    donation_date  DATE NOT NULL,
    status         TEXT NOT NULL DEFAULT 'proposed'
                   CHECK (status IN ('proposed', 'accepted', 'declined', 'donated', 'cancelled')),
    algorithm      TEXT NOT NULL,
    travel_minutes REAL,                         -- from A*
    created_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- The database also protects two hard rules. Declined and cancelled rows do not count.
CREATE UNIQUE INDEX one_unit_per_donor_per_day ON matches (donor_id, donation_date)
    WHERE status NOT IN ('declined', 'cancelled');
CREATE UNIQUE INDEX one_donor_per_unit ON matches (request_id, unit_no)
    WHERE status NOT IN ('declined', 'cancelled');

CREATE TABLE audit_log (
    log_id        TEXT PRIMARY KEY,
    user_id       TEXT REFERENCES users (user_id),
    action        TEXT NOT NULL,                 -- for example 'match_run', 'donor_approved'
    entity        TEXT,
    entity_id     TEXT,
    details       TEXT,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Added to the six planned tables: rules the admin can change (gap_days, max_travel_minutes).
CREATE TABLE settings (
    setting_key   TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL
);
