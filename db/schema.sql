PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE IF NOT EXISTS donors (
    donor_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name               TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    age                INTEGER NOT NULL CHECK (age > 0),
    weight             REAL    NOT NULL CHECK (weight > 0),
    blood_type         TEXT    NOT NULL
        CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    phone              TEXT    NOT NULL CHECK (length(trim(phone)) > 0),
    last_donation_date TEXT
        CHECK (last_donation_date IS NULL OR
               (date(last_donation_date) IS NOT NULL AND date(last_donation_date) = last_donation_date))
);

CREATE TABLE IF NOT EXISTS blood_requests (
    request_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_name   TEXT    NOT NULL CHECK (length(trim(hospital_name)) > 0),
    blood_type      TEXT    NOT NULL
        CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    units_needed    INTEGER NOT NULL CHECK (units_needed > 0),
    units_fulfilled INTEGER NOT NULL DEFAULT 0
        CHECK (units_fulfilled >= 0 AND units_fulfilled <= units_needed),
    request_date    TEXT    NOT NULL
        CHECK (date(request_date) IS NOT NULL AND date(request_date) = request_date),
    status          TEXT    NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','FULFILLED','PARTIAL')),
    CHECK (
        (status = 'PENDING'   AND units_fulfilled = 0) OR
        (status = 'PARTIAL'   AND units_fulfilled > 0 AND units_fulfilled < units_needed) OR
        (status = 'FULFILLED' AND units_fulfilled = units_needed)
    )
);

CREATE TABLE IF NOT EXISTS blood_units (
    unit_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_id        INTEGER NOT NULL,
    blood_type      TEXT    NOT NULL
        CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    collection_date TEXT    NOT NULL
        CHECK (date(collection_date) IS NOT NULL AND date(collection_date) = collection_date),
    expiry_date     TEXT    NOT NULL
        CHECK (date(expiry_date) IS NOT NULL AND date(expiry_date) = expiry_date),
    status          TEXT    NOT NULL DEFAULT 'AVAILABLE'
        CHECK (status IN ('AVAILABLE','ISSUED','EXPIRED')),
    request_id      INTEGER,
    CHECK (expiry_date > collection_date),
    CHECK (
        (status = 'ISSUED' AND request_id IS NOT NULL) OR
        (status IN ('AVAILABLE','EXPIRED') AND request_id IS NULL)
    ),
    FOREIGN KEY (donor_id)   REFERENCES donors(donor_id),
    FOREIGN KEY (request_id) REFERENCES blood_requests(request_id)
);

CREATE TRIGGER IF NOT EXISTS trg_units_type_matches_donor
BEFORE INSERT ON blood_units
WHEN EXISTS (
    SELECT 1 FROM donors
    WHERE donor_id = NEW.donor_id AND blood_type != NEW.blood_type
)
BEGIN
    SELECT RAISE(ABORT, 'Unit blood_type must match donor blood_type');
END;

CREATE TRIGGER IF NOT EXISTS trg_units_type_matches_donor_update
BEFORE UPDATE OF donor_id, blood_type ON blood_units
WHEN EXISTS (
    SELECT 1 FROM donors
    WHERE donor_id = NEW.donor_id AND blood_type != NEW.blood_type
)
BEGIN
    SELECT RAISE(ABORT, 'Unit blood_type must match donor blood_type');
END;

CREATE TRIGGER IF NOT EXISTS trg_donor_blood_type_locked
BEFORE UPDATE OF blood_type ON donors
WHEN NEW.blood_type != OLD.blood_type
 AND EXISTS (SELECT 1 FROM blood_units WHERE donor_id = OLD.donor_id)
BEGIN
    SELECT RAISE(ABORT, 'Donor blood_type cannot change after units were recorded');
END;

CREATE INDEX IF NOT EXISTS idx_units_fefo
    ON blood_units (blood_type, status, expiry_date);
CREATE INDEX IF NOT EXISTS idx_units_donor   ON blood_units (donor_id);
CREATE INDEX IF NOT EXISTS idx_units_request ON blood_units (request_id);

COMMIT;