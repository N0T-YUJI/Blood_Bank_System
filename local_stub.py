from datetime import date, timedelta
from dataclasses import dataclass
from typing import Optional

DEFAULT_SHELF_LIFE_DAYS = 35
MIN_DONATION_INTERVAL_DAYS = 90
MIN_AGE, MAX_AGE, MIN_WEIGHT_KG = 18, 65, 50
LOW_STOCK_LIMIT = 5
BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

BLOOD_COMPATIBILITY = {
    "O-": ["O-"],
    "O+": ["O-", "O+"],
    "A-": ["O-", "A-"],
    "A+": ["O-", "O+", "A-", "A+"],
    "B-": ["O-", "B-"],
    "B+": ["O-", "O+", "B-", "B+"],
    "AB-": ["O-", "A-", "B-", "AB-"],
    "AB+": ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
}


class ValidationError(Exception):
    pass


@dataclass
class Donor:
    donor_id: int
    name: str
    age: int
    weight: float
    blood_type: str
    phone: str
    last_donation_date: Optional[str] = None


@dataclass
class BloodUnit:
    unit_id: int
    donor_id: int
    blood_type: str
    collection_date: str
    expiry_date: str
    status: str = "AVAILABLE"
    request_id: Optional[int] = None


@dataclass
class BloodRequest:
    request_id: int
    hospital_name: str
    blood_type: str
    units_needed: int
    units_fulfilled: int
    request_date: str
    status: str = "PENDING"


_donors = {}
_units = {}
_requests = {}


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


def _mark_expired():
    today = date.today()
    for unit in _units.values():
        if unit.status == "AVAILABLE" and date.fromisoformat(unit.expiry_date) < today:
            unit.status = "EXPIRED"


def register_donor(name, age, weight, blood_type, phone, last_donation_date=None):
    if not name.strip():
        raise ValidationError("Name is required")
    if blood_type not in BLOOD_TYPES:
        raise ValidationError("Invalid blood type")
    if not (MIN_AGE <= age <= MAX_AGE):
        raise ValidationError(f"Age must be between {MIN_AGE} and {MAX_AGE}")
    if weight < MIN_WEIGHT_KG:
        raise ValidationError(f"Weight must be at least {MIN_WEIGHT_KG} kg")
    if not phone.strip():
        raise ValidationError("Phone is required")
    donor_id = max(_donors, default=0) + 1
    _donors[donor_id] = Donor(donor_id, name.strip(), age, weight, blood_type,
                              phone.strip(), last_donation_date)
    return _donors[donor_id]


def list_donors():
    return sorted(_donors.values(), key=lambda d: d.donor_id)


def record_donation(donor_id, collection_date=None):
    donor = _donors.get(donor_id)
    if donor is None:
        raise ValidationError("Donor not found")
    today = date.fromisoformat(collection_date) if collection_date else date.today()
    if donor.last_donation_date:
        last = date.fromisoformat(donor.last_donation_date)
        if (today - last).days < MIN_DONATION_INTERVAL_DAYS:
            raise ValidationError(
                f"Donor last donated less than {MIN_DONATION_INTERVAL_DAYS} days ago")
    unit_id = max(_units, default=0) + 1
    _units[unit_id] = BloodUnit(unit_id, donor_id, donor.blood_type, str(today),
                                str(today + timedelta(days=DEFAULT_SHELF_LIFE_DAYS)))
    donor.last_donation_date = str(today)
    return _units[unit_id]


def list_units(blood_type="", status=""):
    _mark_expired()
    out = [u for u in _units.values()
           if (not blood_type or u.blood_type == blood_type)
           and (not status or u.status == status)]
    return sorted(out, key=lambda u: u.expiry_date)


def get_stock_summary():
    _mark_expired()
    summary = {blood_type: 0 for blood_type in BLOOD_TYPES}
    for unit in _units.values():
        if unit.status == "AVAILABLE":
            summary[unit.blood_type] = summary.get(unit.blood_type, 0) + 1
    return summary


def get_low_stock_alerts(threshold=LOW_STOCK_LIMIT):
    summary = get_stock_summary()
    return [(blood_type, count) for blood_type, count in summary.items()
            if count < threshold]


def process_blood_request(hospital_name, blood_type, units_needed, request_date=None):
    if not hospital_name.strip():
        raise ValidationError("Hospital name is required")
    if blood_type not in BLOOD_TYPES:
        raise ValidationError("Invalid blood type")
    if units_needed <= 0:
        raise ValidationError("Units needed must be greater than zero")
    _mark_expired()
    today = date.today()
    request_id = max(_requests, default=0) + 1
    request = BloodRequest(request_id, hospital_name.strip(), blood_type,
                           units_needed, 0, request_date or str(today), "PENDING")
    _requests[request_id] = request
    compatible = BLOOD_COMPATIBILITY.get(blood_type, [])
    pool = [unit for unit in _units.values()
            if unit.status == "AVAILABLE" and unit.blood_type in compatible
            and date.fromisoformat(unit.expiry_date) >= today]
    pool.sort(key=lambda unit: unit.expiry_date)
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


def list_requests():
    return sorted(_requests.values(), key=lambda r: r.request_id, reverse=True)
