import os
import sqlite3
from contextlib import contextmanager
from datetime import date

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "blood_bank.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "db", "schema.sql")
SEED_PATH = os.path.join(BASE_DIR, "db", "seed.sql")


def _today(today=None):
    return today or date.today().isoformat()


def get_connection(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def _transaction(conn):
    if conn.in_transaction:
        raise RuntimeError("connection already has an open transaction")
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()


def _run_script(conn, path):
    with open(path, encoding="utf-8") as f:
        conn.executescript(f.read())


def init_db(db_path=DB_PATH, with_seed=False):
    conn = get_connection(db_path)
    try:
        _run_script(conn, SCHEMA_PATH)
        if with_seed and conn.execute("SELECT COUNT(*) FROM donors").fetchone()[0] == 0:
            _run_script(conn, SEED_PATH)
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def reset_db(db_path=DB_PATH, confirm=False):
    if not confirm:
        raise RuntimeError("reset_db deletes the database file; call reset_db(confirm=True)")
    if os.path.exists(db_path):
        os.remove(db_path)
    init_db(db_path, with_seed=True)


def add_donor(conn, name, age, weight, blood_type, phone, last_donation_date=None):
    with _transaction(conn):
        cur = conn.execute(
            "INSERT INTO donors (name, age, weight, blood_type, phone, last_donation_date) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, age, weight, blood_type, phone, last_donation_date),
        )
    return cur.lastrowid


def get_donor(conn, donor_id):
    return conn.execute("SELECT * FROM donors WHERE donor_id = ?", (donor_id,)).fetchone()


def list_donors(conn):
    return conn.execute("SELECT * FROM donors ORDER BY donor_id").fetchall()


def record_donation(conn, donor_id, collection_date, expiry_date):
    with _transaction(conn):
        donor = conn.execute(
            "SELECT blood_type FROM donors WHERE donor_id = ?", (donor_id,)
        ).fetchone()
        if donor is None:
            raise ValueError(f"Donor {donor_id} does not exist")
        cur = conn.execute(
            "INSERT INTO blood_units (donor_id, blood_type, collection_date, expiry_date, status) "
            "VALUES (?, ?, ?, ?, 'AVAILABLE')",
            (donor_id, donor["blood_type"], collection_date, expiry_date),
        )
        conn.execute(
            "UPDATE donors SET last_donation_date = ? WHERE donor_id = ?",
            (collection_date, donor_id),
        )
    return cur.lastrowid


def list_units(conn, blood_type=None, status=None):
    sql, params = "SELECT * FROM blood_units WHERE 1=1", []
    if blood_type:
        sql += " AND blood_type = ?"
        params.append(blood_type)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY expiry_date ASC, unit_id ASC"
    return conn.execute(sql, params).fetchall()


def mark_expired_units(conn, today=None):
    with _transaction(conn):
        cur = conn.execute(
            "UPDATE blood_units SET status = 'EXPIRED' "
            "WHERE status = 'AVAILABLE' AND expiry_date <= ?",
            (_today(today),),
        )
    return cur.rowcount


def get_available_units_fefo(conn, compatible_types, limit=None, today=None):
    if not compatible_types:
        return []
    marks = ",".join("?" for _ in compatible_types)
    sql = (
        f"SELECT * FROM blood_units "
        f"WHERE status = 'AVAILABLE' AND expiry_date > ? "
        f"AND blood_type IN ({marks}) "
        f"ORDER BY expiry_date ASC, unit_id ASC"
    )
    params = [_today(today)] + list(compatible_types)
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return conn.execute(sql, params).fetchall()


def count_available_by_type(conn, today=None):
    return conn.execute(
        "SELECT blood_type, COUNT(*) AS available_units FROM blood_units "
        "WHERE status = 'AVAILABLE' AND expiry_date > ? "
        "GROUP BY blood_type ORDER BY blood_type",
        (_today(today),),
    ).fetchall()


def add_request(conn, hospital_name, blood_type, units_needed, request_date):
    with _transaction(conn):
        cur = conn.execute(
            "INSERT INTO blood_requests (hospital_name, blood_type, units_needed, request_date, status) "
            "VALUES (?, ?, ?, ?, 'PENDING')",
            (hospital_name, blood_type, units_needed, request_date),
        )
    return cur.lastrowid


def get_request(conn, request_id):
    return conn.execute(
        "SELECT * FROM blood_requests WHERE request_id = ?", (request_id,)
    ).fetchone()


def list_requests(conn, status=None):
    if status:
        return conn.execute(
            "SELECT * FROM blood_requests WHERE status = ? ORDER BY request_date DESC, request_id DESC",
            (status,),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM blood_requests ORDER BY request_date DESC, request_id DESC"
    ).fetchall()


def allocate_units_atomic(conn, request_id, unit_ids, compatible_types=None, today=None):
    unit_ids = list(unit_ids)
    if not unit_ids or len(set(unit_ids)) != len(unit_ids):
        raise ValueError("unit_ids must be a non-empty list without duplicates")
    today = _today(today)
    with _transaction(conn):
        req = conn.execute(
            "SELECT blood_type, units_needed FROM blood_requests WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if req is None:
            raise ValueError(f"Request {request_id} does not exist")
        types = list(compatible_types) if compatible_types else [req["blood_type"]]
        marks = ",".join("?" for _ in types)
        for uid in unit_ids:
            cur = conn.execute(
                "UPDATE blood_units SET status = 'ISSUED', request_id = ? "
                "WHERE unit_id = ? AND status = 'AVAILABLE' AND request_id IS NULL "
                f"AND expiry_date > ? AND blood_type IN ({marks})",
                [request_id, uid, today] + types,
            )
            if cur.rowcount == 0:
                raise RuntimeError(f"Unit {uid} is not available for this request")
        issued = conn.execute(
            "SELECT COUNT(*) FROM blood_units WHERE request_id = ? AND status = 'ISSUED'",
            (request_id,),
        ).fetchone()[0]
        if issued > req["units_needed"]:
            raise ValueError("Cannot issue more units than the request needs")
        if issued == req["units_needed"]:
            new_status = "FULFILLED"
        elif issued > 0:
            new_status = "PARTIAL"
        else:
            new_status = "PENDING"
        conn.execute(
            "UPDATE blood_requests SET units_fulfilled = ?, status = ? WHERE request_id = ?",
            (issued, new_status, request_id),
        )
    return new_status


def find_fulfilled_mismatches(conn):
    return conn.execute(
        "SELECT r.request_id, r.status, r.units_fulfilled, COUNT(u.unit_id) AS issued_units "
        "FROM blood_requests r "
        "LEFT JOIN blood_units u ON u.request_id = r.request_id AND u.status = 'ISSUED' "
        "GROUP BY r.request_id "
        "HAVING r.units_fulfilled != COUNT(u.unit_id) "
        "OR r.status != CASE WHEN COUNT(u.unit_id) = 0 THEN 'PENDING' "
        "WHEN COUNT(u.unit_id) = r.units_needed THEN 'FULFILLED' ELSE 'PARTIAL' END"
    ).fetchall()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "reset":
        reset_db(confirm=True)
        print("Database reset and seeded:", DB_PATH)
    else:
        init_db(with_seed=True)
        print("Database ready:", DB_PATH)