from contextlib import contextmanager
import csv
from datetime import date
import os
import sqlite3
from typing import Dict, List, Optional, Sequence

import database
from models import ValidationError

Row = Dict[str, object]

SUPPORTED_BLOOD_TYPES: tuple[str, ...] = (
    "A+",
    "A-",
    "AB+",
    "AB-",
    "B+",
    "B-",
    "O+",
    "O-",
)
SUPPORTED_REQUEST_STATUSES: tuple[str, ...] = ("FULFILLED", "PARTIAL", "PENDING")
LOW_STOCK_THRESHOLD = 5
EXPIRY_WARNING_DAYS = 7


def _validate_date_str(date_str: Optional[str], field_name: str = "today_str") -> str:
    if date_str is None:
        return date.today().isoformat()
    if (
        not isinstance(date_str, str)
        or len(date_str) != 10
        or date_str[4] != "-"
        or date_str[7] != "-"
        or not (date_str[:4].isdigit() and date_str[5:7].isdigit() and date_str[8:10].isdigit())
    ):
        raise ValidationError(f"{field_name} must follow YYYY-MM-DD format.")
    try:
        return date.fromisoformat(date_str).isoformat()
    except ValueError as exc:
        raise ValidationError(f"{field_name} is not a valid calendar date: {date_str!r}.") from exc


def _validate_non_negative_int(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{field_name} must be a non-negative integer.")
    return value


@contextmanager
def _use_connection(conn: Optional[sqlite3.Connection] = None):
    """Use the caller's connection, or own and close a connection from database.py."""
    if conn is not None:
        yield conn
        return
    owned_conn = database.get_connection()
    try:
        yield owned_conn
    finally:
        owned_conn.close()


def _fetch_all(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> List[Row]:
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
    finally:
        cur.close()


def report_valid_stock_by_blood_type(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
) -> List[Row]:
    """Return current, consumed, and expired unit counts for every blood type.

    This report is read-only. An AVAILABLE unit past its expiry date is counted as
    expired here without changing its stored status.
    """
    valid_today = _validate_date_str(today_str, "today_str")
    sql = """
        SELECT blood_type,
               SUM(CASE WHEN status = 'AVAILABLE' AND expiry_date > ? THEN 1 ELSE 0 END)
                   AS remaining_units,
               SUM(CASE WHEN status = 'ISSUED' THEN 1 ELSE 0 END) AS consumed_units,
               SUM(CASE WHEN status = 'EXPIRED'
                              OR (status = 'AVAILABLE' AND expiry_date <= ?)
                        THEN 1 ELSE 0 END) AS expired_units,
               COUNT(*) AS total_units
        FROM blood_units
        GROUP BY blood_type
        ORDER BY blood_type ASC
    """
    with _use_connection(conn) as active_conn:
        rows = _fetch_all(active_conn, sql, (valid_today, valid_today))
    counts = {row["blood_type"]: row for row in rows}
    return [
        {
            "blood_type": bt,
            "remaining_units": int(counts[bt]["remaining_units"]) if bt in counts else 0,
            "consumed_units": int(counts[bt]["consumed_units"]) if bt in counts else 0,
            "expired_units": int(counts[bt]["expired_units"]) if bt in counts else 0,
            "total_units": int(counts[bt]["total_units"]) if bt in counts else 0,
        }
        for bt in SUPPORTED_BLOOD_TYPES
    ]


def report_low_stock_alerts(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
    threshold: int = LOW_STOCK_THRESHOLD,
) -> List[Row]:
    """Return blood types with fewer than `threshold` valid units in stock."""
    valid_threshold = _validate_non_negative_int(threshold, "threshold")
    stock_rows = report_valid_stock_by_blood_type(conn, today_str)
    return [
        {
            "blood_type": row["blood_type"],
            "available_units": row["remaining_units"],
            "threshold": valid_threshold,
        }
        for row in stock_rows
        if int(row["remaining_units"]) < valid_threshold
    ]


def report_expiring_soon(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
    days: int = EXPIRY_WARNING_DAYS,
) -> List[Row]:
    """List valid AVAILABLE units expiring within `days`, including their donor."""
    valid_today = _validate_date_str(today_str, "today_str")
    valid_days = _validate_non_negative_int(days, "days")
    sql = """
        SELECT u.unit_id,
               u.blood_type,
               d.name AS donor_name,
               u.collection_date AS donation_date,
               u.expiry_date,
               CAST(julianday(u.expiry_date) - julianday(?) AS INTEGER) AS days_remaining
        FROM blood_units AS u
        JOIN donors AS d ON d.donor_id = u.donor_id
        WHERE u.status = 'AVAILABLE'
          AND u.expiry_date > ?
          AND u.expiry_date <= date(?, ?)
        ORDER BY u.expiry_date ASC, u.unit_id ASC
    """
    with _use_connection(conn) as active_conn:
        return _fetch_all(
            active_conn,
            sql,
            (valid_today, valid_today, valid_today, f"+{valid_days} days"),
        )


def report_requests_by_status(conn: Optional[sqlite3.Connection] = None) -> List[Row]:
    """Return request totals for every supported status, including zero counts."""
    sql = """
        SELECT status,
               COUNT(*) AS requests_count
        FROM blood_requests
        GROUP BY status
        ORDER BY status ASC
    """
    with _use_connection(conn) as active_conn:
        rows = _fetch_all(active_conn, sql)
    counts = {row["status"]: int(row["requests_count"]) for row in rows}
    return [
        {"status": status, "requests_count": counts.get(status, 0)}
        for status in SUPPORTED_REQUEST_STATUSES
    ]


def report_hospital_consumption(conn: Optional[sqlite3.Connection] = None) -> List[Row]:
    """Return request-level hospital consumption based on issued, linked units."""
    sql = """
        SELECT r.request_id,
               r.hospital_name,
               r.blood_type,
               r.request_date,
               r.units_needed AS requested_units,
               COUNT(u.unit_id) AS consumed_units,
               r.units_needed - COUNT(u.unit_id) AS remaining_units,
               r.status
        FROM blood_requests AS r
        LEFT JOIN blood_units AS u
               ON u.request_id = r.request_id
              AND u.status = 'ISSUED'
        GROUP BY r.request_id, r.hospital_name, r.blood_type, r.request_date,
                 r.units_needed, r.status
        ORDER BY r.request_date DESC, r.request_id DESC
    """
    with _use_connection(conn) as active_conn:
        return _fetch_all(active_conn, sql)


def report_unfulfilled_requests(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
) -> List[Row]:
    """Return open requests, actual remaining demand, and current same-type stock."""
    valid_today = _validate_date_str(today_str, "today_str")
    sql = """
        SELECT r.request_id,
               r.hospital_name,
               r.blood_type,
               r.units_needed,
               COALESCE(issued.consumed_units, 0) AS consumed_units,
               r.units_needed - COALESCE(issued.consumed_units, 0) AS units_remaining,
               r.status,
               r.request_date,
               (SELECT COUNT(*)
                  FROM blood_units AS stock
                 WHERE stock.blood_type = r.blood_type
                   AND stock.status = 'AVAILABLE'
                   AND stock.expiry_date > ?) AS available_same_type
        FROM blood_requests AS r
        LEFT JOIN (
            SELECT request_id, COUNT(*) AS consumed_units
            FROM blood_units
            WHERE status = 'ISSUED'
            GROUP BY request_id
        ) AS issued ON issued.request_id = r.request_id
        WHERE r.units_needed > COALESCE(issued.consumed_units, 0)
        ORDER BY r.request_date ASC, r.request_id ASC
    """
    with _use_connection(conn) as active_conn:
        return _fetch_all(active_conn, sql, (valid_today,))


def export_report_to_csv(
    rows: List[Row],
    filepath: str,
    fieldnames: Optional[Sequence[str]] = None,
) -> int:
    """Write report rows to UTF-8 CSV; pass fieldnames for a header-only export."""
    if fieldnames is None:
        if not rows:
            raise ValueError("rows is empty; pass fieldnames to export a header-only CSV.")
        fieldnames = list(rows[0].keys())

    parent = os.path.dirname(os.path.abspath(filepath))
    os.makedirs(parent, exist_ok=True)

    with open(filepath, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    import sys

    today = date.today().isoformat()
    if len(sys.argv) > 1:
        connection = sqlite3.connect(sys.argv[1])
    else:
        connection = database.get_connection()
    try:
        print(report_valid_stock_by_blood_type(connection, today))
        print(report_low_stock_alerts(connection, today))
        print(report_expiring_soon(connection, today))
        print(report_requests_by_status(connection))
        print(report_hospital_consumption(connection))
        print(report_unfulfilled_requests(connection, today))
    finally:
        connection.close()
