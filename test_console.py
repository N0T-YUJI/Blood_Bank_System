import csv
from datetime import date, timedelta
from pathlib import Path
import inspect
import os
import sqlite3
import tempfile

import database
from models import ValidationError
import reports
import service


TEST_DB_PATH: Path | None = None

_orig_get_connection = database.get_connection


def _test_get_connection(db_path=None):
    target = TEST_DB_PATH if db_path is None else db_path
    if target is None:
        return _orig_get_connection()
    try:
        return _orig_get_connection(target)
    except TypeError:
        conn = sqlite3.connect(str(target))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn


database.get_connection = _test_get_connection


def setup_clean_db() -> None:
    if TEST_DB_PATH is None:
        raise RuntimeError("TEST_DB_PATH must be initialized inside run_all_tests()")
    for suffix in ("", "-wal", "-shm"):
        target = Path(f"{TEST_DB_PATH}{suffix}")
        if target.exists():
            os.remove(target)

    params = inspect.signature(database.init_db).parameters
    if "db_path" in params:
        database.init_db(db_path=TEST_DB_PATH, with_seed=False)
    else:
        database.init_db(with_seed=False)


_CONN_PARAM_NAMES = {"conn", "connection"}
_DATE_PARAM_NAMES = {
    "today", "today_str", "as_of", "as_of_date", "reference_date", "current_date", "on_date",
}


def _call_report(fn, conn, today_str: str, extra: dict | None = None):
    """Call a report function according to its parameter NAMES (not their count).

    - conn / connection      -> the open connection
    - today / today_str ...  -> today's date string
    - db_path                -> left at its default if it has one, otherwise TEST_DB_PATH
    - anything in `extra`    -> passed by name if the function accepts it
    - any other required parameter -> TypeError (we never guess)
    """
    extra = extra or {}
    kwargs = {}
    for index, (name, p) in enumerate(inspect.signature(fn).parameters.items()):
        if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        if name in _CONN_PARAM_NAMES:
            kwargs[name] = conn
        elif name in _DATE_PARAM_NAMES:
            kwargs[name] = today_str
        elif name in extra:
            kwargs[name] = extra[name]
        elif name == "db_path":
            if p.default is inspect.Parameter.empty:
                kwargs[name] = TEST_DB_PATH
            # else: keep the default, never feed it a date
        elif index == 0 and p.default is inspect.Parameter.empty:
            kwargs[name] = conn  # first unknown required param is assumed to be the connection
        elif p.default is inspect.Parameter.empty:
            raise TypeError(
                f"Cannot supply required parameter '{name}' of {fn.__name__}{inspect.signature(fn)}"
            )
    return fn(**kwargs)


def _extract_group_counts(rows) -> dict[str, int]:
    if isinstance(rows, dict):
        return {str(k): int(v) for k, v in rows.items()}

    counts: dict[str, int] = {}
    for row in rows:
        if isinstance(row, tuple):
            key, val = row[0], row[1]
        else:
            row_dict = dict(row)
            values = list(row_dict.values())
            key = row_dict.get("blood_type") or row_dict.get("status") or values[0]
            val = next(
                (
                    row_dict[k]
                    for k in (
                        "count",
                        "valid_units",
                        "available_units",
                        "remaining_units",
                        "units",
                        "total",
                    )
                    if k in row_dict
                ),
                values[1],
            )
        counts[str(key)] = int(val)
    return counts


def test_1_donor_registration_and_validation() -> None:
    setup_clean_db()

    donor = service.register_donor(
        full_name="Ahmed Hassan",
        age=28,
        weight=75.0,
        blood_type="O+",
        phone="01012345678",
    )
    assert donor.donor_id is not None, "Expected donor_id to be assigned"
    assert len(service.list_donors()) == 1, "Expected 1 donor in database"

    invalid_cases = [
        ("Underage", dict(full_name="Ali", age=17, weight=65.0, blood_type="O+", phone="01011111111")),
        ("Overage", dict(full_name="Mahmoud", age=66, weight=70.0, blood_type="A+", phone="01022222222")),
        ("Low weight", dict(full_name="Mona", age=25, weight=49.5, blood_type="B+", phone="01033333333")),
        ("Invalid blood type", dict(full_name="Omar", age=30, weight=80.0, blood_type="X+", phone="01044444444")),
        ("Empty phone", dict(full_name="Nour", age=24, weight=60.0, blood_type="AB+", phone="   ")),
    ]
    for label, kwargs in invalid_cases:
        try:
            service.register_donor(**kwargs)
            raise AssertionError(f"Expected ValidationError for {label}")
        except ValidationError:
            pass


def test_2_donation_shelf_life_and_cooldown() -> None:
    setup_clean_db()

    today = date.today()
    today_str = today.isoformat()
    expected_expiry = (today + timedelta(days=35)).isoformat()

    donor = service.register_donor("Sara Ali", 30, 62.0, "A+", "01112345678")
    unit = service.record_donation(donor.donor_id, collection_date=today_str)

    assert unit.blood_type == "A+", f"Expected A+, got {unit.blood_type}"
    assert unit.status == "AVAILABLE", f"Expected AVAILABLE, got {unit.status}"
    assert unit.expiry_date == expected_expiry, (
        f"Expected expiry {expected_expiry}, got {unit.expiry_date}"
    )

    try:
        service.record_donation(donor.donor_id, collection_date=today_str)
        raise AssertionError("Expected ValidationError for immediate repeat donation")
    except ValidationError:
        pass


def test_3_fefo_allocation_and_fulfillment() -> None:
    setup_clean_db()

    today = date.today()
    d1 = service.register_donor("Donor Early", 29, 70.0, "B+", "01211111111")
    d2 = service.register_donor("Donor Late", 32, 74.0, "B+", "01222222222")

    older_unit = service.record_donation(
        d1.donor_id, collection_date=(today - timedelta(days=20)).isoformat()
    )
    newer_unit = service.record_donation(
        d2.donor_id, collection_date=(today - timedelta(days=5)).isoformat()
    )

    req = service.create_and_fulfill_request("Benha University Hospital", "B+", 1)
    assert req.status == "FULFILLED", f"Expected FULFILLED, got {req.status}"
    assert req.units_fulfilled == 1, f"Expected 1 unit fulfilled, got {req.units_fulfilled}"

    issued = service.list_units(blood_type="B+", status="ISSUED")
    available = service.list_units(blood_type="B+", status="AVAILABLE")

    assert len(issued) == 1 and issued[0].unit_id == older_unit.unit_id, (
        "FEFO failed: expected earliest-expiring unit to be issued first"
    )
    assert len(available) == 1 and available[0].unit_id == newer_unit.unit_id, (
        "Expected newer unit to remain AVAILABLE"
    )


def test_4_insufficient_stock_partial_and_pending() -> None:
    setup_clean_db()

    donor = service.register_donor("Tarek Adel", 35, 82.0, "AB+", "01511111111")
    service.record_donation(donor.donor_id)

    partial_req = service.create_and_fulfill_request("El-Amiri Hospital", "AB+", 3)
    assert partial_req.status == "PARTIAL", f"Expected PARTIAL, got {partial_req.status}"
    assert partial_req.units_fulfilled == 1, (
        f"Expected 1 unit fulfilled, got {partial_req.units_fulfilled}"
    )

    pending_req = service.create_and_fulfill_request("Emergency Center", "O-", 2)
    assert pending_req.status == "PENDING", f"Expected PENDING, got {pending_req.status}"
    assert pending_req.units_fulfilled == 0, (
        f"Expected 0 units fulfilled, got {pending_req.units_fulfilled}"
    )


def test_5_auto_expiration_of_outdated_units() -> None:
    setup_clean_db()

    today = date.today()
    donor = service.register_donor("Heba Sami", 27, 58.0, "A-", "01055555555")
    service.record_donation(
        donor.donor_id, collection_date=(today - timedelta(days=40)).isoformat()
    )

    expired_count = service.expire_outdated_units()
    assert expired_count == 1, f"Expected 1 expired unit, got {expired_count}"

    expired_units = service.list_units(blood_type="A-", status="EXPIRED")
    assert len(expired_units) == 1, "Expected unit status to be EXPIRED"


def test_6_reports_with_expected_values() -> None:
    setup_clean_db()

    today_str = date.today().isoformat()

    d_o1 = service.register_donor("Youssef Kamel", 31, 76.0, "O+", "01066666661")
    d_o2 = service.register_donor("Salma Nabil", 26, 61.0, "O+", "01066666662")
    d_b1 = service.register_donor("Karim Adel", 29, 73.0, "B-", "01066666663")
    d_b2 = service.register_donor("Nadia Samir", 34, 65.0, "B-", "01066666664")

    service.record_donation(d_o1.donor_id)
    service.record_donation(d_o2.donor_id)
    service.record_donation(d_b1.donor_id)
    service.record_donation(d_b2.donor_id)

    conn = database.get_connection()
    try:
        stock_before = _extract_group_counts(
            _call_report(reports.report_valid_stock_by_blood_type, conn, today_str)
        )
        assert stock_before.get("O+") == 2, f"Expected O+ remaining = 2, got {stock_before}"
        assert stock_before.get("B-") == 2, f"Expected B- remaining = 2, got {stock_before}"
    finally:
        conn.close()

    req1 = service.create_and_fulfill_request("Hospital Alpha", "O+", 1)
    assert req1.status == "FULFILLED", f"Expected FULFILLED, got {req1.status}"
    assert req1.units_fulfilled == 1, f"Expected units_fulfilled=1, got {req1.units_fulfilled}"

    req2 = service.create_and_fulfill_request("Hospital Beta", "O+", 3)
    assert req2.status == "PARTIAL", f"Expected PARTIAL, got {req2.status}"
    assert req2.units_fulfilled == 1, f"Expected units_fulfilled=1, got {req2.units_fulfilled}"

    req3 = service.create_and_fulfill_request("Hospital Gamma", "AB-", 2)
    assert req3.status == "PENDING", f"Expected PENDING, got {req3.status}"
    assert req3.units_fulfilled == 0, f"Expected units_fulfilled=0, got {req3.units_fulfilled}"

    conn = database.get_connection()
    try:
        status_counts = _extract_group_counts(
            _call_report(reports.report_requests_by_status, conn, today_str)
        )
        assert status_counts.get("FULFILLED") == 1, f"Expected FULFILLED=1, got {status_counts}"
        assert status_counts.get("PARTIAL") == 1, f"Expected PARTIAL=1, got {status_counts}"
        assert status_counts.get("PENDING") == 1, f"Expected PENDING=1, got {status_counts}"

        unfulfilled = _call_report(reports.report_unfulfilled_requests, conn, today_str)
        assert len(unfulfilled) == 2, f"Expected 2 unfulfilled requests, got {len(unfulfilled)}"

        stock_after = _extract_group_counts(
            _call_report(reports.report_valid_stock_by_blood_type, conn, today_str)
        )
        assert stock_after.get("O+", 0) == 0, f"Expected O+ remaining = 0, got {stock_after}"
        assert stock_after.get("B-") == 2, f"Expected B- remaining = 2, got {stock_after}"
        stock_rows = _call_report(reports.report_valid_stock_by_blood_type, conn, today_str)
        stock_by_type = {row["blood_type"]: row for row in stock_rows}
        assert stock_by_type["O+"]["consumed_units"] == 2
        assert stock_by_type["O+"]["total_units"] == 2
        assert stock_by_type["B-"]["total_units"] == 2
    finally:
        conn.close()


def test_7_expired_unit_never_issued() -> None:
    setup_clean_db()

    today = date.today()
    donor = service.register_donor("Mostafa Fawzy", 33, 79.0, "O+", "01088888888")
    # 36 days ago + 35 days shelf life = expired 1 day ago
    service.record_donation(
        donor.donor_id, collection_date=(today - timedelta(days=36)).isoformat()
    )

    service.expire_outdated_units()
    req = service.create_and_fulfill_request("General Hospital", "O+", 1)

    assert req.status == "PENDING", f"Expected PENDING, got {req.status}"
    assert req.units_fulfilled == 0, f"Expected units_fulfilled=0, got {req.units_fulfilled}"
    issued_units = service.list_units(blood_type="O+", status="ISSUED")
    assert len(issued_units) == 0, f"Found {len(issued_units)} ISSUED units, expected 0"


def test_8_cooldown_boundary_89_vs_90_days() -> None:
    setup_clean_db()

    today = date.today()
    today_str = today.isoformat()

    # Donor 1: donated 89 days ago -> must fail with ValidationError
    donor_89 = service.register_donor("Khaled Omar", 34, 81.0, "O+", "01099999991")
    service.record_donation(
        donor_89.donor_id, collection_date=(today - timedelta(days=89)).isoformat()
    )
    try:
        service.record_donation(donor_89.donor_id, collection_date=today_str)
        raise AssertionError("Expected ValidationError when only 89 days have passed")
    except ValidationError:
        pass

    # Donor 2: donated exactly 90 days ago -> must succeed
    donor_90 = service.register_donor("Mona Tarek", 29, 64.0, "A+", "01099999992")
    service.record_donation(
        donor_90.donor_id, collection_date=(today - timedelta(days=90)).isoformat()
    )
    new_unit = service.record_donation(donor_90.donor_id, collection_date=today_str)
    assert new_unit.status == "AVAILABLE", (
        f"Expected AVAILABLE unit at exact 90-day boundary, got {new_unit.status}"
    )


def test_9_report_expiring_soon() -> None:
    setup_clean_db()

    today = date.today()
    today_str = today.isoformat()

    d_old = service.register_donor("Hany Salah", 30, 77.0, "O+", "01077777771")
    d_new = service.register_donor("Reem Fathy", 28, 60.0, "A+", "01077777772")

    # 30 days ago + 35 shelf life = 5 days left -> should show up as "expiring soon"
    service.record_donation(
        d_old.donor_id, collection_date=(today - timedelta(days=30)).isoformat()
    )
    # collected today = 35 days left -> must NOT show up
    service.record_donation(d_new.donor_id, collection_date=today_str)

    window = 7
    conn = database.get_connection()
    try:
        rows = _call_report(
            reports.report_expiring_soon,
            conn,
            today_str,
            extra={
                "days": window,
                "within_days": window,
                "threshold_days": window,
                "days_ahead": window,
            },
        )
    finally:
        conn.close()

    assert len(rows) == 1, f"Expected exactly 1 expiring-soon unit, got {len(rows)}"
    assert rows[0]["blood_type"] == "O+", f"Expected the O+ unit, got {rows[0]['blood_type']}"
    assert rows[0]["donor_name"] == "Hany Salah"
    assert rows[0]["donation_date"] == (today - timedelta(days=30)).isoformat()
    assert rows[0]["days_remaining"] == 5, (
        f"Expected 5 days remaining, got {rows[0]['days_remaining']}"
    )


def test_10_reports_on_empty_database() -> None:
    setup_clean_db()

    today_str = date.today().isoformat()

    conn = database.get_connection()
    try:
        stock = _extract_group_counts(
            _call_report(reports.report_valid_stock_by_blood_type, conn, today_str)
        )
        assert sum(stock.values()) == 0, f"Expected zero stock on empty DB, got {stock}"

        status_counts = _extract_group_counts(
            _call_report(reports.report_requests_by_status, conn, today_str)
        )
        assert sum(status_counts.values()) == 0, (
            f"Expected zero requests on empty DB, got {status_counts}"
        )

        unfulfilled = _call_report(reports.report_unfulfilled_requests, conn, today_str)
        assert len(unfulfilled) == 0, f"Expected 0 unfulfilled on empty DB, got {len(unfulfilled)}"

        expiring = _call_report(reports.report_expiring_soon, conn, today_str)
        assert len(expiring) == 0, f"Expected 0 expiring on empty DB, got {len(expiring)}"
    finally:
        conn.close()


def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    # utf-8-sig because export_report_to_csv writes a BOM (so Excel opens it correctly)
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def test_11_csv_export_of_report() -> None:
    setup_clean_db()

    today_str = date.today().isoformat()
    donor = service.register_donor("Dina Magdy", 27, 59.0, "B+", "01044444441")
    service.record_donation(donor.donor_id)

    conn = database.get_connection()
    try:
        rows = _call_report(reports.report_valid_stock_by_blood_type, conn, today_str)
    finally:
        conn.close()

    out_path = TEST_DB_PATH.parent / "stock_report.csv"
    written = reports.export_report_to_csv(rows, str(out_path))
    assert written == len(rows), f"Expected return value {len(rows)}, got {written}"
    assert out_path.exists(), "CSV file was not created"

    header, data = _read_csv(out_path)
    assert len(data) == len(rows), f"Expected {len(rows)} CSV rows, got {len(data)}"

    assert header == [
        "blood_type",
        "remaining_units",
        "consumed_units",
        "expired_units",
        "total_units",
    ], f"Unexpected header: {header}"
    by_type = {r["blood_type"]: int(r["remaining_units"]) for r in data}
    assert by_type.get("B+") == 1, f"Expected B+ = 1 in CSV, got {by_type}"
    assert by_type.get("O-") == 0, f"Expected O- = 0 in CSV, got {by_type}"


def test_12_csv_export_empty_rows() -> None:
    setup_clean_db()

    # No rows and no fieldnames -> there is no way to build a header, must raise ValueError
    bad_path = TEST_DB_PATH.parent / "should_not_exist.csv"
    try:
        reports.export_report_to_csv([], str(bad_path))
        raise AssertionError("Expected ValueError for empty rows without fieldnames")
    except ValueError:
        pass

    # No rows but explicit fieldnames -> header-only CSV, returns 0
    header_only = TEST_DB_PATH.parent / "header_only.csv"
    written = reports.export_report_to_csv([], str(header_only), fieldnames=["status", "requests_count"])
    assert written == 0, f"Expected 0 rows written, got {written}"

    header, data = _read_csv(header_only)
    assert header == ["status", "requests_count"], f"Unexpected header: {header}"
    assert data == [], f"Expected no data rows, got {data}"


def test_13_past_request_date_rejected() -> None:
    setup_clean_db()

    past_date = (date.today() - timedelta(days=1)).isoformat()
    before_count = len(service.list_requests())

    try:
        service.create_and_fulfill_request(
            hospital_name="Cairo General Hospital",
            blood_type="O+",
            units_needed=1,
            request_date=past_date,
        )
        raise AssertionError("Expected ValidationError for past request_date")
    except ValidationError:
        pass

    after_count = len(service.list_requests())
    assert after_count == before_count, (
        f"Expected request count to remain {before_count}, got {after_count}"
    )


def test_14_hospital_consumption_uses_issued_units() -> None:
    setup_clean_db()

    donor_one = service.register_donor("Nour Adel", 30, 67.0, "O+", "01012345001")
    donor_two = service.register_donor("Salma Adel", 29, 63.0, "O+", "01012345006")
    service.record_donation(donor_one.donor_id)
    service.record_donation(donor_two.donor_id)

    partial = service.create_and_fulfill_request("Cairo Hospital", "O+", 3)
    pending = service.create_and_fulfill_request("Delta Hospital", "A-", 1)
    assert partial.status == "PARTIAL"
    assert pending.status == "PENDING"

    conn = database.get_connection()
    try:
        rows = reports.report_hospital_consumption(conn)
    finally:
        conn.close()

    by_hospital = {row["hospital_name"]: row for row in rows}
    assert by_hospital["Cairo Hospital"]["requested_units"] == 3
    assert by_hospital["Cairo Hospital"]["consumed_units"] == 2
    assert by_hospital["Cairo Hospital"]["remaining_units"] == 1
    assert by_hospital["Cairo Hospital"]["status"] == "PARTIAL"
    assert by_hospital["Delta Hospital"]["consumed_units"] == 0
    assert by_hospital["Delta Hospital"]["remaining_units"] == 1
    assert by_hospital["Delta Hospital"]["status"] == "PENDING"


def test_15_inventory_report_counts_units_without_mutating() -> None:
    setup_clean_db()

    donor_a = service.register_donor("A Donor", 30, 67.0, "A+", "01012345002")
    donor_b = service.register_donor("B Donor", 31, 68.0, "B+", "01012345003")
    donor_o = service.register_donor("O Donor", 32, 69.0, "O+", "01012345004")
    service.record_donation(donor_a.donor_id)
    service.record_donation(donor_b.donor_id)
    service.create_and_fulfill_request("North Hospital", "B+", 1)

    conn = database.get_connection()
    try:
        collection_date = date.today() - timedelta(days=40)
        expiry_date = collection_date + timedelta(days=35)
        conn.execute(
            "INSERT INTO blood_units "
            "(donor_id, blood_type, collection_date, expiry_date, status) "
            "VALUES (?, 'O+', ?, ?, 'AVAILABLE')",
            (donor_o.donor_id, collection_date.isoformat(), expiry_date.isoformat()),
        )
        conn.commit()

        rows = reports.report_valid_stock_by_blood_type(conn)
        by_type = {row["blood_type"]: row for row in rows}
        assert by_type["A+"] == {
            "blood_type": "A+",
            "remaining_units": 1,
            "consumed_units": 0,
            "expired_units": 0,
            "total_units": 1,
        }
        assert by_type["B+"]["remaining_units"] == 0
        assert by_type["B+"]["consumed_units"] == 1
        assert by_type["B+"]["total_units"] == 1
        assert by_type["O+"]["expired_units"] == 1
        assert by_type["O+"]["total_units"] == 1

        stored_status = conn.execute(
            "SELECT status FROM blood_units WHERE donor_id = ?", (donor_o.donor_id,)
        ).fetchone()[0]
        assert stored_status == "AVAILABLE", (
            "Inventory report must not change the stored status of an expired AVAILABLE unit"
        )
    finally:
        conn.close()


def test_16_low_stock_alert_threshold_validation() -> None:
    setup_clean_db()

    donor = service.register_donor("A Donor", 30, 67.0, "A+", "01012345005")
    service.record_donation(donor.donor_id)

    alerts = reports.report_low_stock_alerts(threshold=2)
    by_type = {row["blood_type"]: row for row in alerts}
    assert by_type["A+"]["available_units"] == 1
    assert by_type["A-"]["available_units"] == 0
    assert by_type["A-"]["threshold"] == 2
    assert reports.report_low_stock_alerts(threshold=0) == []

    for invalid_threshold in (-1, True, 1.5):
        try:
            reports.report_low_stock_alerts(threshold=invalid_threshold)
            raise AssertionError(f"Expected ValidationError for threshold={invalid_threshold!r}")
        except ValidationError:
            pass


def run_all_tests() -> None:
    tests = [
        ("Test 1: Donor Registration & Input Validation", test_1_donor_registration_and_validation),
        ("Test 2: Donation 35-Day Shelf Life & 90-Day Cooldown", test_2_donation_shelf_life_and_cooldown),
        ("Test 3: FEFO Allocation & Request Fulfillment", test_3_fefo_allocation_and_fulfillment),
        ("Test 4: Insufficient Stock (PARTIAL & PENDING)", test_4_insufficient_stock_partial_and_pending),
        ("Test 5: Automatic Expiration of Outdated Units", test_5_auto_expiration_of_outdated_units),
        ("Test 6: Reports & Inventory Expected Values", test_6_reports_with_expected_values),
        ("Test 7: Expired Unit Never Issued", test_7_expired_unit_never_issued),
        ("Test 8: Cooldown Boundary (89 Days vs 90 Days)", test_8_cooldown_boundary_89_vs_90_days),
        ("Test 9: Report Expiring Soon", test_9_report_expiring_soon),
        ("Test 10: Reports on Empty Database", test_10_reports_on_empty_database),
        ("Test 11: CSV Export of a Report", test_11_csv_export_of_report),
        ("Test 12: CSV Export With Empty Rows", test_12_csv_export_empty_rows),
        ("Test 13: Past Request Date Rejected", test_13_past_request_date_rejected),
        ("Test 14: Hospital Consumption Report", test_14_hospital_consumption_uses_issued_units),
        ("Test 15: Inventory Buckets & Read-Only Report", test_15_inventory_report_counts_units_without_mutating),
        ("Test 16: Low Stock Threshold Validation", test_16_low_stock_alert_threshold_validation),
    ]

    print("=" * 62)
    passed = 0
    failed = 0

    global TEST_DB_PATH
    with tempfile.TemporaryDirectory() as tmp_dir:
        TEST_DB_PATH = Path(tmp_dir) / "test_blood_bank.db"
        for attr in ("DB_PATH", "DEFAULT_DB_PATH", "DATABASE_PATH"):
            if hasattr(database, attr):
                setattr(database, attr, TEST_DB_PATH)

        try:
            for label, test_fn in tests:
                try:
                    test_fn()
                    print(f"[PASS] {label}")
                    passed += 1
                except Exception as exc:
                    print(f"[FAIL] {label} -> {type(exc).__name__}: {exc}")
                    failed += 1
        finally:
            TEST_DB_PATH = None

    print("-" * 62)
    print(f"Result: {passed}/{len(tests)} tests passed.")
    print("=" * 62)

    if failed > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    run_all_tests()
