from datetime import date, timedelta
from pathlib import Path
import inspect
import os
import sqlite3

import database
from models import ValidationError
import service

try:
    import reports
except ImportError:
    reports = None


TEST_DB_PATH = Path(__file__).resolve().parent / "test_console_temp.db"

for attr in ("DB_PATH", "DEFAULT_DB_PATH", "DATABASE_PATH"):
    if hasattr(database, attr):
        setattr(database, attr, TEST_DB_PATH)

_orig_get_connection = database.get_connection


def _test_get_connection(db_path=None):
    target = TEST_DB_PATH if db_path is None else db_path
    try:
        return _orig_get_connection(target)
    except TypeError:
        conn = sqlite3.connect(str(target))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn


database.get_connection = _test_get_connection


class SkipTest(Exception):
    """Raised when an optional module (like reports.py) is unavailable."""


def cleanup_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        target = Path(f"{TEST_DB_PATH}{suffix}")
        if target.exists():
            try:
                os.remove(target)
            except OSError:
                pass


def setup_clean_db() -> None:
    cleanup_db()
    params = inspect.signature(database.init_db).parameters
    if "db_path" in params:
        database.init_db(db_path=TEST_DB_PATH, with_seed=False)
    else:
        database.init_db(with_seed=False)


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


def test_6_low_stock_threshold_and_reports() -> None:
    setup_clean_db()

    d1 = service.register_donor("Youssef Kamel", 31, 76.0, "O+", "01066666666")
    d2 = service.register_donor("Salma Nabil", 26, 61.0, "O+", "01077777777")
    service.record_donation(d1.donor_id)
    service.record_donation(d2.donor_id)

    alerts = service.get_low_stock_alerts(threshold=5)
    alert_types = {item["blood_type"] for item in alerts}
    assert "O+" in alert_types, "Expected O+ (< 5 units) to trigger low-stock alert"

    if reports is None:
        raise SkipTest("reports.py is not available")

    conn = database.get_connection()
    today_str = date.today().isoformat()
    try:
        report_funcs = [
            fn
            for name, fn in vars(reports).items()
            if inspect.isfunction(fn)
            and getattr(fn, "__module__", "") == reports.__name__
            and not name.startswith("_")
            and not name.startswith("export")
        ]
        assert len(report_funcs) >= 1, "No report functions found in reports.py"
        for fn in report_funcs:
            req_params = [
                p
                for p in inspect.signature(fn).parameters.values()
                if p.default is inspect.Parameter.empty
                and p.kind
                in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            ]
            if len(req_params) == 0:
                result = fn()
            elif len(req_params) == 1:
                result = fn(conn)
            elif len(req_params) == 2:
                result = fn(conn, today_str)
            else:
                continue
            assert result is not None, f"{fn.__name__} returned None"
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
    assert len(issued_units) == 0, f"Expected 0 ISSUED units, found {len(issued_units)}"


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


def run_all_tests() -> None:
    tests = [
        ("Test 1: Donor Registration & Input Validation", test_1_donor_registration_and_validation),
        ("Test 2: Donation 35-Day Shelf Life & 90-Day Cooldown", test_2_donation_shelf_life_and_cooldown),
        ("Test 3: FEFO Allocation & Request Fulfillment", test_3_fefo_allocation_and_fulfillment),
        ("Test 4: Insufficient Stock (PARTIAL & PENDING)", test_4_insufficient_stock_partial_and_pending),
        ("Test 5: Automatic Expiration of Outdated Units", test_5_auto_expiration_of_outdated_units),
        ("Test 6: Low-Stock Threshold (< 5) & Reports Integration", test_6_low_stock_threshold_and_reports),
        ("Test 7: Expired Unit Never Issued", test_7_expired_unit_never_issued),
        ("Test 8: Cooldown Boundary (89 Days vs 90 Days)", test_8_cooldown_boundary_89_vs_90_days),
    ]

    print("=" * 62)
    passed = 0
    skipped = 0
    try:
        for label, test_fn in tests:
            try:
                test_fn()
                print(f"[PASS] {label}")
                passed += 1
            except SkipTest as exc:
                print(f"[SKIP] {label} -> {exc}")
                skipped += 1
            except (AssertionError, Exception) as exc:
                print(f"[FAIL] {label} -> {type(exc).__name__}: {exc}")
    finally:
        cleanup_db()

    print("-" * 62)
    summary = f"Result: {passed}/{len(tests)} tests passed"
    if skipped:
        summary += f" ({skipped} skipped)"
    print(summary + ".")
    print("=" * 62)


if __name__ == "__main__":
    run_all_tests()