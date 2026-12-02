class ValidationError(Exception):
    """Custom exception raised when a blood bank business rule is violated."""
    pass


class Donor:
    def __init__(
        self,
        donor_id=None,
        name="",
        age=0,
        weight=0.0,
        blood_type="",
        phone="",
        last_donation_date=None,
    ):
        self.donor_id = donor_id
        self.name = name
        self.age = age
        self.weight = weight
        self.blood_type = blood_type
        self.phone = phone
        self.last_donation_date = last_donation_date

    def __repr__(self):
        return (
            f"Donor(donor_id={self.donor_id}, name='{self.name}', "
            f"blood_type='{self.blood_type}', last_donation_date='{self.last_donation_date}')"
        )


class BloodUnit:
    def __init__(
        self,
        unit_id=None,
        donor_id=None,
        blood_type="",
        collection_date="",
        expiry_date="",
        status="AVAILABLE",
        request_id=None,
    ):
        self.unit_id = unit_id
        self.donor_id = donor_id
        self.blood_type = blood_type
        self.collection_date = collection_date
        self.expiry_date = expiry_date
        self.status = status
        self.request_id = request_id

    def __repr__(self):
        return (
            f"BloodUnit(unit_id={self.unit_id}, blood_type='{self.blood_type}', "
            f"expiry_date='{self.expiry_date}', status='{self.status}', request_id={self.request_id})"
        )


class BloodRequest:
    def __init__(
        self,
        request_id=None,
        hospital_name="",
        blood_type="",
        units_needed=0,
        units_fulfilled=0,
        request_date="",
        status="PENDING",
    ):
        self.request_id = request_id
        self.hospital_name = hospital_name
        self.blood_type = blood_type
        self.units_needed = units_needed
        self.units_fulfilled = units_fulfilled
        self.request_date = request_date
        self.status = status

    def __repr__(self):
        return (
            f"BloodRequest(request_id={self.request_id}, hospital_name='{self.hospital_name}', "
            f"blood_type='{self.blood_type}', units_needed={self.units_needed}, "
            f"units_fulfilled={self.units_fulfilled}, status='{self.status}')"
        )
