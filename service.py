from models import ValidationError, Donor, BloodUnit, BloodRequest

# RBC Blood Compatibility Map:
# Key = Requested / Recipient blood type
# Value = List of compatible Donor blood types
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


def register_donor(name, age, weight, blood_type, phone, last_donation_date=None):
    """Validate donor details and register a new donor."""
    pass


def record_donation(donor_id, collection_date=None):
    """Check 90-day eligibility rule, add new BloodUnit (35-day expiry), and update donor."""
    pass


def process_blood_request(hospital_name, blood_type, units_needed, request_date=None):
    """Fulfill hospital request using compatible non-expired units (FEFO) or raise ValidationError."""
    pass


def get_stock_summary():
    """Return available non-expired unit counts grouped by blood type."""
    pass


def get_low_stock_alerts(threshold=3):
    """Return blood types with available stock below the threshold (default: 3 units)."""
    pass
