"""
Console Test Suite for #09 Blood Bank Manager
Tests donor validation, 90-day cooldown, 35-day shelf life, FEFO allocation,
PARTIAL/PENDING request handling, expiration, low-stock alerts (< 5), and reports.
"""

from datetime import date, timedelta
import os
import sqlite3

import database
from models import ValidationError
import reports
import service

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEST_DB_PATH = os.path.join(BASE_DIR, "test_blood_bank.db")


def setup_clean_db() -> None:
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)
    database.init_db(db_path=TEST_DB_PATH, with_seed=False)


def cleanup_db() -> None:
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)


def test_1_donor_registration_and_validation() -> None:
    donor = service.register_donor(
        full_name="Ahmed Hassan",
        age=28,
        weight=80.0,
        blood_type="O+",
        phone="01012345678",
        db_path=TEST_DB_PATH,
    )
    assert donor.donor_id is not None and donor.donor_id > 0
    assert donor.name == "Ahmed Hassan"
    assert donor.blood_type == "O+"

    # Invalid age (< 18)
    try:
        service.register_donor("Young Donor", 16, 65.0, "A+", "01000000001", db_path=TEST_DB_PATH)
        raise AssertionError("Expected ValidationError for age < 18")
    except ValidationError:
        pass

    # Invalid weight (< 50 kg)
    try:
        service.register_donor("Underweight Donor", 25, 45.0, "A+", "01000000002", db_path=TEST_DB_PATH)
        raise AssertionError("Expected ValidationError for weight < 50 kg")
    except ValidationError:
        pass

    # Invalid blood type
    try:
        service.register_donor("Bad Type", 25, 70.0, "X+", "01000000003", db_path=TEST_DB_PATH)
        raise AssertionError("Expected ValidationError for invalid blood_type")
    except ValidationError:
        pass


def test_2_donation_shelf_life_and_90_day_cooldown() -> None:
    donor = service.register_donor(
        full_name="Sara Ali",
        age=26,
        weight=62.0,
        blood_type="A+",
        phone="01022222222",
        db_path=TEST_DB_PATH,
    )

    first_date = date.today() - timedelta(days=100)
    expected_expiry = (first_date + timedelta(days=35)).isoformat()

    unit_1 = service.record_donation(
        donor_id=donor.donor_id,
        collection_date=first_date.isoformat(),
        db_path=TEST_DB_PATH,
    )
    assert unit_1.blood_type == "A+"
    assert unit_1.expiry_date == expected_expiry

    # Attempt second donation after only 40 days (< 90 days cooldown) -> must fail
    too_soon_date = (first_date + timedelta(days=40)).isoformat()
    try:
        service.record_donation(
            donor_id=donor.donor_id,
            collection_date=too_soon_date,
            db_path=TEST_DB_PATH,
        )
        raise AssertionError("Expected ValidationError for donation within 90-day cooldown")
    except ValidationError:
        pass

    # Attempt donation after 95 days (>= 90 days cooldown) -> must succeed
    valid_second_date = (first_date + timedelta(days=95)).isoformat()
    unit_2 = service.record_donation(
        donor_id=donor.donor_id,
        collection_date=valid_second_date,
        db_path=TEST_DB_PATH,
    )
    assert unit_2.unit_id > unit_1.unit_id


def test_3_fefo_allocation_and_fulfilled_request() -> None:
    d_old = service.register_donor("Omar Khaled", 30, 85.0, "O+", "01033333331", db_path=TEST_DB_PATH)
    d_new = service.register_donor("Mona Ibrahim", 29, 64.0, "O+", "01033333332", db_path=TEST_DB_PATH)

    older_col = (date.today() - timedelta(days=15)).isoformat()  # expires in 20 days
    newer_col = (date.today() - timedelta(days=2)).isoformat()   # expires in 33 days

    unit_older = service.record_donation(d_old.donor_id, collection_date=older_col, db_path=TEST_DB_PATH)
    unit_newer = service.record_donation(d_new.donor_id, collection_date=newer_col, db_path=TEST_DB_PATH)

    req = service.create_and_fulfill_request(
        hospital_name="Cairo University Hospital",
        blood_type="O+",
        units_needed=1,
        db_path=TEST_DB_PATH,
    )
    assert req.status == "FULFILLED", f"Expected FULFILLED, got {req.status}"
    assert req.units_fulfilled == 1

    issued_units = service.list_units(blood_type="O+", status="ISSUED", db_path=TEST_DB_PATH)
    issued_ids = {u.unit_id for u in issued_units}
    assert unit_older.unit_id in issued_ids, "FEFO failed: older unit should be issued first"
    assert unit_newer.unit_id not in issued_ids, "FEFO failed: newer unit should remain available"


def test_4_insufficient_stock_partial_and_pending() -> None:
    partial_req = service.create_and_fulfill_request(
        hospital_name="Ain Shams Hospital",
        blood_type="O+",
        units_needed=3,
        db_path=TEST_DB_PATH,
    )
    assert partial_req.status == "PARTIAL", f"Expected PARTIAL, got {partial_req.status}"
    assert partial_req.units_fulfilled == 1

    pending_req = service.create_and_fulfill_request(
        hospital_name="Dar El Fouad Hospital",
        blood_type="AB-",
        units_needed=2,
        db_path=TEST_DB_PATH,
    )
    assert pending_req.status == "PENDING", f"Expected PENDING, got {pending_req.status}"
    assert pending_req.units_fulfilled == 0


def test_5_auto_expiration_of_outdated_units() -> None:
    donor = service.register_donor("Tamer Wael", 34, 88.0, "B+", "01044444444", db_path=TEST_DB_PATH)
    old_collection = (date.today() - timedelta(days=40)).isoformat()
    expired_unit = service.record_donation(donor.donor_id, collection_date=old_collection, db_path=TEST_DB_PATH)

    expired_count = service.expire_outdated_units(db_path=TEST_DB_PATH)
    assert expired_count >= 1

    expired_list = service.list_units(blood_type="B+", status="EXPIRED", db_path=TEST_DB_PATH)
    assert any(u.unit_id == expired_unit.unit_id for u in expired_list)


def test_6_low_stock_threshold_5_and_reports() -> None:
    for i in range(5):
        d = service.register_donor(f"A- Donor {i+1}", 25 + i, 70.0, "A-", f"0105555550{i}", db_path=TEST_DB_PATH)
        service.record_donation(d.donor_id, db_path=TEST_DB_PATH)

    for i in range(2):
        d = service.register_donor(f"B- Donor {i+1}", 27 + i, 72.0, "B-", f"0106666660{i}", db_path=TEST_DB_PATH)
        service.record_donation(d.donor_id, db_path=TEST_DB_PATH)

    alerts = service.get_low_stock_alerts(threshold=5, db_path=TEST_DB_PATH)
    alert_map = {item["blood_type"]: item["available_units"] for item in alerts}

    assert "A-" not in alert_map, "A- has 5 units and should not trigger < 5 alert"
    assert alert_map.get("B-") == 2, f"Expected B- alert with 2 units, got {alert_map.get('B-')}"

    today_str = date.today().isoformat()
    conn = sqlite3.connect(TEST_DB_PATH)
    try:
        stock_summary = reports.report_valid_stock_by_blood_type(conn, today_str)
        req_summary = reports.report_requests_by_status(conn)
        unfulfilled = reports.report_unfulfilled_requests(conn, today_str)
        assert len(stock_summary) >= 2
        assert len(req_summary) == 3
        assert len(unfulfilled) == 2
    finally:
        conn.close()


def run_all_tests() -> None:
    tests = [
        ("Test 1: Donor Registration & Input Validation", test_1_donor_registration_and_validation),
        ("Test 2: Donation 35-Day Shelf Life & 90-Day Cooldown", test_2_donation_shelf_life_and_90_day_cooldown),
        ("Test 3: FEFO Allocation & Request Fulfillment", test_3_fefo_allocation_and_fulfilled_request),
        ("Test 4: Insufficient Stock (PARTIAL & PENDING)", test_4_insufficient_stock_partial_and_pending),
        ("Test 5: Automatic Expiration of Outdated Units", test_5_auto_expiration_of_outdated_units),
        ("Test 6: Low-Stock Threshold (< 5) & Reports Integration", test_6_low_stock_threshold_5_and_reports),
    ]

    print("=" * 62)
    print("  #09 Blood Bank Manager — Console Test Suite")
    print("=" * 62)

    setup_clean_db()
    passed = 0
    try:
        for label, fn in tests:
            fn()
            passed += 1
            print(f"[PASS] {label}")
    finally:
        cleanup_db()

    print("-" * 62)
    print(f"Result: {passed}/{len(tests)} tests passed successfully.")
    print("=" * 62)


if __name__ == "__main__":
    run_all_tests()