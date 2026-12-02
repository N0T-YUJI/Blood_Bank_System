import csv
import os
import sqlite3
from typing import Dict, List, Optional, Sequence

Row = Dict[str, object]

ALL_BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blood_bank.db")


def _fetch_all(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> List[Row]:
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
    finally:
        cur.close()


def report_valid_stock_by_blood_type(conn: sqlite3.Connection, today_str: str) -> List[Row]:
    sql = """
        SELECT blood_type,
               COUNT(*) AS available_units
        FROM blood_units
        WHERE status = 'AVAILABLE'
          AND expiry_date > ?
        GROUP BY blood_type
    """
    counts = {blood_type: 0 for blood_type in ALL_BLOOD_TYPES}
    for row in _fetch_all(conn, sql, (today_str,)):
        counts[row["blood_type"]] = row["available_units"]
    return [
        {"blood_type": blood_type, "available_units": counts[blood_type]}
        for blood_type in sorted(counts)
    ]


def report_expiring_soon(conn: sqlite3.Connection, today_str: str, days: int = 7) -> List[Row]:
    if days < 0:
        raise ValueError("days must be non-negative")
    sql = """
        SELECT unit_id,
               blood_type,
               expiry_date,
               CAST(julianday(expiry_date) - julianday(?) AS INTEGER) AS days_left
        FROM blood_units
        WHERE status = 'AVAILABLE'
          AND expiry_date > ?
          AND expiry_date <= date(?, ?)
        ORDER BY expiry_date ASC
    """
    return _fetch_all(conn, sql, (today_str, today_str, today_str, f"+{int(days)} days"))


def report_requests_by_status(conn: sqlite3.Connection) -> List[Row]:
    sql = """
        SELECT status,
               COUNT(*) AS requests_count
        FROM blood_requests
        GROUP BY status
        ORDER BY status ASC
    """
    return _fetch_all(conn, sql)


def report_unfulfilled_requests(conn: sqlite3.Connection, today_str: str) -> List[Row]:
    sql = """
        SELECT r.request_id,
               r.hospital_name,
               r.blood_type,
               r.units_needed,
               r.units_fulfilled,
               (r.units_needed - r.units_fulfilled) AS units_remaining,
               r.status,
               r.request_date,
               COUNT(u.unit_id) AS available_same_type
        FROM blood_requests r
        LEFT JOIN blood_units u
               ON u.blood_type = r.blood_type
              AND u.status = 'AVAILABLE'
              AND u.expiry_date > ?
        WHERE r.status IN ('PARTIAL', 'PENDING')
        GROUP BY r.request_id, r.hospital_name, r.blood_type,
                 r.units_needed, r.units_fulfilled, r.status, r.request_date
        ORDER BY r.request_date ASC
    """
    return _fetch_all(conn, sql, (today_str,))


def export_report_to_csv(
    rows: List[Row],
    filepath: str,
    fieldnames: Optional[Sequence[str]] = None,
) -> int:
    if fieldnames is None:
        if not rows:
            raise ValueError("rows is empty; pass fieldnames to export a header-only CSV.")
        fieldnames = list(rows[0].keys())

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


if __name__ == "__main__":
    import sys
    from datetime import date

    db_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB_PATH
    today = date.today().strftime("%Y-%m-%d")

    connection = sqlite3.connect(db_path)
    try:
        print(report_valid_stock_by_blood_type(connection, today))
        print(report_expiring_soon(connection, today))
        print(report_requests_by_status(connection))
        print(report_unfulfilled_requests(connection, today))
    finally:
        connection.close()
