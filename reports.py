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
SUPPORTED_REQUEST_STATUSES: tuple[str, ...] = (
    "FULFILLED",
    "PARTIAL",
    "PENDING",
)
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
    valid_today = _validate_date_str(today_str, "today_str")
    sql = """
        SELECT blood_type,
               COUNT(*) AS available_units
        FROM blood_units
        WHERE status = 'AVAILABLE'
          AND expiry_date > ?
        GROUP BY blood_type
        ORDER BY blood_type ASC
    """
    with _use_connection(conn) as active_conn:
        rows = _fetch_all(active_conn, sql, (valid_today,))
    counts = {row["blood_type"]: int(row["available_units"]) for row in rows}
    return [
        {"blood_type": bt, "available_units": counts.get(bt, 0)}
        for bt in SUPPORTED_BLOOD_TYPES
    ]


def report_expiring_soon(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
    days: int = EXPIRY_WARNING_DAYS,
) -> List[Row]:
    valid_today = _validate_date_str(today_str, "today_str")
    valid_days = _validate_non_negative_int(days, "days")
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
    with _use_connection(conn) as active_conn:
        return _fetch_all(
            active_conn,
            sql,
            (valid_today, valid_today, valid_today, f"+{valid_days} days"),
        )


def report_low_stock_alerts(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
    threshold: int = LOW_STOCK_THRESHOLD,
) -> List[Row]:
    valid_threshold = _validate_non_negative_int(threshold, "threshold")
    rows = report_valid_stock_by_blood_type(conn, today_str)
    return [row for row in rows if row["available_units"] < valid_threshold]


def report_requests_by_status(conn: Optional[sqlite3.Connection] = None) -> List[Row]:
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
        {"status": st, "requests_count": counts.get(st, 0)}
        for st in SUPPORTED_REQUEST_STATUSES
    ]


def report_unfulfilled_requests(
    conn: Optional[sqlite3.Connection] = None,
    today_str: Optional[str] = None,
) -> List[Row]:
    valid_today = _validate_date_str(today_str, "today_str")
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
    with _use_connection(conn) as active_conn:
        return _fetch_all(active_conn, sql, (valid_today,))


def export_report_to_csv(
    rows: List[Row],
    filepath: str,
    fieldnames: Optional[Sequence[str]] = None,
) -> int:
    if fieldnames is None:
        if not rows:
            raise ValueError("rows is empty; pass fieldnames to export a header-only CSV.")
        fieldnames = list(rows[0].keys())

    parent = os.path.dirname(os.path.abspath(filepath))
    if parent:
        os.makedirs(parent, exist_ok=True)

    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


if __name__ == "__main__":
    import sys

    today = date.today().strftime("%Y-%m-%d")

    connection = sqlite3.connect(sys.argv[1]) if len(sys.argv) > 1 else database.get_connection()
    try:
        print(report_valid_stock_by_blood_type(connection, today))
        print(report_low_stock_alerts(connection, today))
        print(report_expiring_soon(connection, today))
        print(report_requests_by_status(connection))
        print(report_unfulfilled_requests(connection, today))
    finally:
        connection.close()
