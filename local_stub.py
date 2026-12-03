from datetime import date, timedelta
from models import BloodRequest, BloodUnit, Donor, ValidationError

DEFAULT_SHELF_LIFE_DAYS = 35
MIN_DONATION_INTERVAL_DAYS = 90
MIN_AGE, MAX_AGE, MIN_WEIGHT_KG = 18, 65, 50
LOW_STOCK_LIMIT = 5
BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
UNIT_STATUSES = ["AVAILABLE", "ISSUED", "EXPIRED"]
REQUEST_STATUSES = ["PENDING", "PARTIAL", "FULFILLED"]


_donors = {}
_units = {}
_requests = {}


def _parse_day(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ValidationError("Date must follow YYYY-MM-DD format.")


def _seed():
    today = date.today()
    _donors[1] = Donor(1, "Ahmed Ali", 25, 75, "O+", "01000000000",
                       str(today - timedelta(days=120)))
    _donors[2] = Donor(2, "Sara Hassan", 31, 62, "A+", "01100000000",
                       str(today - timedelta(days=200)))
    stock = [("O+", 9), ("O-", 4), ("A+", 7), ("A-", 3),
             ("B+", 6), ("B-", 2), ("AB+", 5), ("AB-", 1)]
    unit_id = 0
    for blood_type, count in stock:
        for step in range(count):
            unit_id += 1
            left = 5 + step * 3
            _units[unit_id] = BloodUnit(
                unit_id, 1, blood_type,
                str(today - timedelta(days=DEFAULT_SHELF_LIFE_DAYS - left)),
                str(today + timedelta(days=left)), "AVAILABLE")
    unit_id += 1
    _units[unit_id] = BloodUnit(unit_id, 1, "O+",
                                str(today - timedelta(days=20)),
                                str(today + timedelta(days=15)), "ISSUED", 1)
    unit_id += 1
    _units[unit_id] = BloodUnit(unit_id, 2, "B-",
                                str(today - timedelta(days=40)),
                                str(today - timedelta(days=5)), "AVAILABLE")


_seed()


def _mark_expired(day=None):
    today = date.today() if day is None else day
    changed = 0
    for unit in _units.values():
        if unit.status == "AVAILABLE" and date.fromisoformat(unit.expiry_date) <= today:
            unit.status = "EXPIRED"
            changed += 1
    return changed


def register_donor(full_name, age, weight, blood_type, phone, last_donation_date=None):
    if not isinstance(full_name, str) or not full_name.strip():
        raise ValidationError("full_name must be a non-empty string.")
    if isinstance(age, bool) or not isinstance(age, int):
        raise ValidationError("age must be an integer.")
    if not (MIN_AGE <= age <= MAX_AGE):
        raise ValidationError(f"Donor age must be between {MIN_AGE} and {MAX_AGE}.")
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise ValidationError("weight must be a number.")
    if weight < MIN_WEIGHT_KG:
        raise ValidationError(f"Donor weight must be at least {MIN_WEIGHT_KG} kg.")
    if blood_type not in BLOOD_TYPES:
        raise ValidationError("Invalid blood type.")
    if not isinstance(phone, str) or not phone.strip():
        raise ValidationError("phone must be a non-empty string.")
    last_date = None
    if last_donation_date is not None:
        last_date = str(_parse_day(last_donation_date))
    donor_id = max(_donors, default=0) + 1
    _donors[donor_id] = Donor(donor_id, full_name.strip(), age, float(weight),
                              blood_type, phone.strip(), last_date)
    return _donors[donor_id]


def list_donors():
    return sorted(_donors.values(), key=lambda d: d.donor_id)


def record_donation(donor_id, collection_date=None):
    donor = _donors.get(donor_id)
    if donor is None:
        raise ValidationError("Donor does not exist.")
    today = date.today()
    day = today if collection_date is None else _parse_day(collection_date)
    if day > today:
        raise ValidationError("collection_date cannot be in the future.")
    if donor.last_donation_date:
        last = date.fromisoformat(donor.last_donation_date)
        elapsed = (day - last).days
        if elapsed < 0:
            raise ValidationError("collection_date cannot be earlier than last_donation_date.")
        if elapsed < MIN_DONATION_INTERVAL_DAYS:
            raise ValidationError(f"Donor must wait at least {MIN_DONATION_INTERVAL_DAYS} "
                                  f"days between donations.")
    unit_id = max(_units, default=0) + 1
    _units[unit_id] = BloodUnit(unit_id, donor_id, donor.blood_type, str(day),
                                str(day + timedelta(days=DEFAULT_SHELF_LIFE_DAYS)))
    donor.last_donation_date = str(day)
    return _units[unit_id]


def list_units(blood_type=None, status=None):
    if blood_type is not None and blood_type not in BLOOD_TYPES:
        raise ValidationError("Invalid blood type.")
    if status is not None and status not in UNIT_STATUSES:
        raise ValidationError("Invalid unit status.")
    _mark_expired()
    units = [u for u in _units.values()
             if (blood_type is None or u.blood_type == blood_type)
             and (status is None or u.status == status)]
    return sorted(units, key=lambda u: (u.expiry_date, u.unit_id))


def get_low_stock_alerts(threshold=LOW_STOCK_LIMIT):
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold < 0:
        raise ValidationError("threshold must be a non-negative integer.")
    _mark_expired()
    counts = {blood_type: 0 for blood_type in BLOOD_TYPES}
    for unit in _units.values():
        if unit.status == "AVAILABLE":
            counts[unit.blood_type] = counts.get(unit.blood_type, 0) + 1
    return [{"blood_type": blood_type, "available_units": counts[blood_type],
             "threshold": threshold}
            for blood_type in BLOOD_TYPES if counts[blood_type] < threshold]


def expire_outdated_units(today_str=None):
    day = date.today() if today_str is None else _parse_day(today_str)
    return _mark_expired(day)


def create_and_fulfill_request(hospital_name, blood_type, units_needed, request_date=None):
    if not isinstance(hospital_name, str) or not hospital_name.strip():
        raise ValidationError("hospital_name must be a non-empty string.")
    if blood_type not in BLOOD_TYPES:
        raise ValidationError("Invalid blood type.")
    if isinstance(units_needed, bool) or not isinstance(units_needed, int):
        raise ValidationError("units_needed must be an integer.")
    if units_needed <= 0:
        raise ValidationError("units_needed must be greater than 0.")
    today = date.today()
    day = today if request_date is None else _parse_day(request_date)
    if day > today:
        raise ValidationError("request_date cannot be in the future.")
    _mark_expired(day)
    request_id = max(_requests, default=0) + 1
    request = BloodRequest(request_id, hospital_name.strip(), blood_type,
                           units_needed, 0, str(day), "PENDING")
    _requests[request_id] = request
    pool = [unit for unit in _units.values()
            if unit.status == "AVAILABLE" and unit.blood_type == blood_type
            and date.fromisoformat(unit.expiry_date) > day]
    pool.sort(key=lambda unit: (unit.expiry_date, unit.unit_id))
    for unit in pool[:units_needed]:
        unit.status = "ISSUED"
        unit.request_id = request_id
        request.units_fulfilled += 1
    if request.units_fulfilled == 0:
        request.status = "PENDING"
    elif request.units_fulfilled < request.units_needed:
        request.status = "PARTIAL"
    else:
        request.status = "FULFILLED"
    return request


def list_requests(status=None):
    if status is not None and status not in REQUEST_STATUSES:
        raise ValidationError("Invalid request status.")
    requests = [r for r in _requests.values() if status is None or r.status == status]
    return sorted(requests, key=lambda r: (r.request_date, r.request_id), reverse=True)
