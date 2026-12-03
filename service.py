from __future__ import annotations

from contextlib import contextmanager
from datetime import date, timedelta
import math
import sqlite3

import database
from models import BloodRequest, BloodUnit, Donor, ValidationError

VALID_BLOOD_TYPES: tuple[str, ...] = (
    "A+",
    "A-",
    "B+",
    "B-",
    "AB+",
    "AB-",
    "O+",
    "O-",
)
_VALID_BLOOD_TYPE_SET: frozenset[str] = frozenset(VALID_BLOOD_TYPES)
_VALID_UNIT_STATUSES: frozenset[str] = frozenset({"AVAILABLE", "ISSUED", "EXPIRED"})
_VALID_REQUEST_STATUSES: frozenset[str] = frozenset({"PENDING", "PARTIAL", "FULFILLED"})

MIN_DONOR_AGE = 18
MAX_DONOR_AGE = 65
MIN_DONOR_WEIGHT_KG = 50.0
DONATION_COOLDOWN_DAYS = 90
UNIT_SHELF_LIFE_DAYS = 35


@contextmanager
def _open_connection(db_path: str | None = None):
    target_path = database.DB_PATH if db_path is None else db_path
    conn = database.get_connection(target_path)
    try:
        yield conn
    finally:
        conn.close()


def _today_str() -> str:
    return date.today().isoformat()


def _validate_non_empty_str(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _validate_blood_type(blood_type: str) -> str:
    if not isinstance(blood_type, str) or blood_type.strip() not in _VALID_BLOOD_TYPE_SET:
        raise ValidationError(
            f"Invalid blood_type {blood_type!r}. Must be one of {', '.join(VALID_BLOOD_TYPES)}."
        )
    return blood_type.strip()


def _parse_date(date_str: str, field_name: str = "date") -> date:
    if (
        not isinstance(date_str, str)
        or len(date_str) != 10
        or date_str[4] != "-"
        or date_str[7] != "-"
        or not (date_str[:4].isdigit() and date_str[5:7].isdigit() and date_str[8:10].isdigit())
    ):
        raise ValidationError(f"{field_name} must follow YYYY-MM-DD format.")
    try:
        return date.fromisoformat(date_str)
    except ValueError as exc:
        raise ValidationError(f"{field_name} is not a valid calendar date: {date_str!r}.") from exc


def _parse_non_future_date(date_str: str, field_name: str) -> date:
    parsed = _parse_date(date_str, field_name)
    today = date.today()
    if parsed > today:
        raise ValidationError(
            f"{field_name} ({parsed.isoformat()}) cannot be in the future (today is {today.isoformat()})."
        )
    return parsed


def _validate_int(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be an integer.")
    return value


def _validate_donor_age(age: int) -> int:
    age = _validate_int(age, "age")
    if not (MIN_DONOR_AGE <= age <= MAX_DONOR_AGE):
        raise ValidationError(
            f"Donor age must be between {MIN_DONOR_AGE} and {MAX_DONOR_AGE}."
        )
    return age


def _validate_donor_weight(weight: float) -> float:
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise ValidationError("Donor weight must be a number.")
    weight_f = float(weight)
    if not math.isfinite(weight_f) or weight_f < MIN_DONOR_WEIGHT_KG:
        raise ValidationError(
            f"Donor weight must be at least {MIN_DONOR_WEIGHT_KG} kg."
        )
    return weight_f


def _validate_cooldown(last_donation_date: str | None, collection_date: date) -> None:
    if last_donation_date is None:
        return
    last_date = _parse_date(last_donation_date, "last_donation_date")
    days_elapsed = (collection_date - last_date).days
    if days_elapsed < 0:
        raise ValidationError(
            f"collection_date ({collection_date.isoformat()}) cannot be earlier than "
            f"last_donation_date ({last_donation_date})."
        )
    if days_elapsed < DONATION_COOLDOWN_DAYS:
        raise ValidationError(
            f"Donor must wait at least {DONATION_COOLDOWN_DAYS} days between donations "
            f"(only {days_elapsed} days elapsed since {last_donation_date})."
        )


def _row_to_donor(row) -> Donor:
    keys = row.keys()
    # database.py/schema.sql uses column `name`, whereas CONTRACT.md names it `full_name`.
    donor_name = row["full_name"] if "full_name" in keys else row["name"]
    return Donor(
        donor_id=row["donor_id"],
        name=donor_name,
        age=row["age"],
        weight=row["weight"],
        blood_type=row["blood_type"],
        phone=row["phone"],
        last_donation_date=row["last_donation_date"],
    )


def _row_to_unit(row) -> BloodUnit:
    return BloodUnit(
        unit_id=row["unit_id"],
        donor_id=row["donor_id"],
        blood_type=row["blood_type"],
        collection_date=row["collection_date"],
        expiry_date=row["expiry_date"],
        status=row["status"],
        request_id=row["request_id"],
    )


def _row_to_request(row) -> BloodRequest:
    return BloodRequest(
        request_id=row["request_id"],
        hospital_name=row["hospital_name"],
        blood_type=row["blood_type"],
        units_needed=row["units_needed"],
        units_fulfilled=row["units_fulfilled"],
        status=row["status"],
        request_date=row["request_date"],
    )


def register_donor(
    full_name: str,
    age: int,
    weight: float,
    blood_type: str,
    phone: str,
    last_donation_date: str | None = None,
    db_path: str | None = None,
) -> Donor:
    """Validate donor details and register a new donor in the database."""
    clean_name = _validate_non_empty_str(full_name, "full_name")
    valid_age = _validate_donor_age(age)
    valid_weight = _validate_donor_weight(weight)
    valid_blood_type = _validate_blood_type(blood_type)
    clean_phone = _validate_non_empty_str(phone, "phone")

    valid_last_date: str | None = None
    if last_donation_date is not None:
        valid_last_date = _parse_date(last_donation_date, "last_donation_date").isoformat()

    with _open_connection(db_path) as conn:
        try:
            donor_id = database.add_donor(
                conn,
                clean_name,
                valid_age,
                valid_weight,
                valid_blood_type,
                clean_phone,
                valid_last_date,
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Database constraint violation while registering donor: {exc}") from exc
        row = database.get_donor(conn, donor_id)
        return _row_to_donor(row)


def record_donation(
    donor_id: int,
    collection_date: str | None = None,
    db_path: str | None = None,
) -> BloodUnit:
    """Validate donor eligibility and 90-day cooldown, then record a 35-day blood unit."""
    valid_donor_id = _validate_int(donor_id, "donor_id")
    if valid_donor_id <= 0:
        raise ValidationError("donor_id must be a positive integer.")

    col_date_str = _today_str() if collection_date is None else collection_date
    col_date = _parse_non_future_date(col_date_str, "collection_date")
    col_date_iso = col_date.isoformat()
    expiry_date_iso = (col_date + timedelta(days=UNIT_SHELF_LIFE_DAYS)).isoformat()

    with _open_connection(db_path) as conn:
        donor_row = database.get_donor(conn, valid_donor_id)
        if donor_row is None:
            raise ValidationError(f"Donor {valid_donor_id} does not exist.")

        _validate_donor_age(donor_row["age"])
        _validate_donor_weight(donor_row["weight"])
        _validate_cooldown(donor_row["last_donation_date"], col_date)

        try:
            unit_id = database.record_donation(
                conn,
                valid_donor_id,
                col_date_iso,
                expiry_date_iso,
            )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Database constraint violation while recording donation: {exc}") from exc
        return BloodUnit(
            unit_id=unit_id,
            donor_id=valid_donor_id,
            blood_type=donor_row["blood_type"],
            collection_date=col_date_iso,
            expiry_date=expiry_date_iso,
            status="AVAILABLE",
            request_id=None,
        )


def create_and_fulfill_request(
    hospital_name: str,
    blood_type: str,
    units_needed: int,
    request_date: str | None = None,
    db_path: str | None = None,
) -> BloodRequest:
    """Create a hospital blood request and allocate available units via FEFO."""
    clean_hospital = _validate_non_empty_str(hospital_name, "hospital_name")
    valid_blood_type = _validate_blood_type(blood_type)
    valid_units_needed = _validate_int(units_needed, "units_needed")
    if valid_units_needed <= 0:
        raise ValidationError("units_needed must be greater than 0.")

    req_date_str = _today_str() if request_date is None else request_date
    parsed_req_date = _parse_non_future_date(req_date_str, "request_date")
    today = date.today()
    if parsed_req_date < today:
        raise ValidationError(
            f"request_date ({parsed_req_date.isoformat()}) cannot be earlier than today ({today.isoformat()})."
        )
    req_date_iso = parsed_req_date.isoformat()

    with _open_connection(db_path) as conn:
        database.mark_expired_units(conn, today=req_date_iso)

        try:
            request_id = database.add_request(
                conn,
                clean_hospital,
                valid_blood_type,
                valid_units_needed,
                req_date_iso,
            )

            fefo_rows = database.get_available_units_fefo(
                conn,
                [valid_blood_type],
                limit=valid_units_needed,
                today=req_date_iso,
            )
            if fefo_rows:
                unit_ids = [row["unit_id"] for row in fefo_rows]
                database.allocate_units_atomic(
                    conn,
                    request_id,
                    unit_ids,
                    compatible_types=[valid_blood_type],
                    today=req_date_iso,
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"Database constraint violation while processing request: {exc}") from exc

        req_row = database.get_request(conn, request_id)
        return _row_to_request(req_row)


def list_donors(db_path: str | None = None) -> list[Donor]:
    """Return all registered donors ordered by donor_id."""
    with _open_connection(db_path) as conn:
        return [_row_to_donor(row) for row in database.list_donors(conn)]


def list_units(
    blood_type: str | None = None,
    status: str | None = None,
    db_path: str | None = None,
) -> list[BloodUnit]:
    """Auto-expire outdated units and return blood units optionally filtered by blood_type and status."""
    valid_blood_type: str | None = None
    if blood_type is not None:
        valid_blood_type = _validate_blood_type(blood_type)

    valid_status: str | None = None
    if status is not None:
        if not isinstance(status, str) or status.strip() not in _VALID_UNIT_STATUSES:
            raise ValidationError(
                f"Invalid unit status {status!r}. Must be one of {', '.join(sorted(_VALID_UNIT_STATUSES))}."
            )
        valid_status = status.strip()

    with _open_connection(db_path) as conn:
        database.mark_expired_units(conn, today=_today_str())
        rows = database.list_units(conn, blood_type=valid_blood_type, status=valid_status)
        return [_row_to_unit(row) for row in rows]


def list_requests(
    status: str | None = None,
    db_path: str | None = None,
) -> list[BloodRequest]:
    """Return blood requests optionally filtered by status."""
    valid_status: str | None = None
    if status is not None:
        if not isinstance(status, str) or status.strip() not in _VALID_REQUEST_STATUSES:
            raise ValidationError(
                f"Invalid request status {status!r}. Must be one of {', '.join(sorted(_VALID_REQUEST_STATUSES))}."
            )
        valid_status = status.strip()

    with _open_connection(db_path) as conn:
        rows = database.list_requests(conn, status=valid_status)
        return [_row_to_request(row) for row in rows]


def get_low_stock_alerts(
    threshold: int = 5,
    db_path: str | None = None,
) -> list[dict]:
    """Auto-expire outdated units and return alerts for blood types with fewer than `threshold` available units."""
    valid_threshold = _validate_int(threshold, "threshold")
    if valid_threshold < 0:
        raise ValidationError("threshold must be a non-negative integer.")

    today_iso = _today_str()
    with _open_connection(db_path) as conn:
        database.mark_expired_units(conn, today=today_iso)
        rows = database.count_available_by_type(conn, today=today_iso)

    counts = {row["blood_type"]: row["available_units"] for row in rows}
    alerts: list[dict] = []
    for bt in VALID_BLOOD_TYPES:
        available = counts.get(bt, 0)
        if available < valid_threshold:
            alerts.append(
                {
                    "blood_type": bt,
                    "available_units": available,
                    "threshold": valid_threshold,
                }
            )
    return alerts


def expire_outdated_units(
    today_str: str | None = None,
    db_path: str | None = None,
) -> int:
    """Mark all AVAILABLE units with expiry_date <= today_str as EXPIRED and return the count."""
    effective_today = _today_str() if today_str is None else _parse_date(today_str, "today_str").isoformat()
    with _open_connection(db_path) as conn:
        return database.mark_expired_units(conn, today=effective_today)
