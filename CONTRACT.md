# Project Contract: LifeLink — Blood Bank Management System (#09)

## 1. Tech Stack & 3-Tier Architecture
- **Language & Tools:** Python 3, `sqlite3`, `tkinter` (Desktop GUI).
- **Strict Import Direction (No Circular Imports):**
  - `models.py` (Owner: Mohamed Mahmoud `@mohamed7-code`): Standard library only (`dataclasses`, `typing`). Defines `Donor`, `BloodUnit`, `BloodRequest`, and `ValidationError`.
  - `database.py`, `schema.sql`, `seed.sql` (Owner: Mohamed Arabi Farag `@mohammedaraby2007-cpu`): Imports `sqlite3` / standard library only. Handles schema init, CRUD, and `BEGIN IMMEDIATE` atomic transactions.
  - `reports.py` (Owner: Mohamed Abdelnaby `@mohamedabdelnabyatta-beep`): Imports `database`, `sqlite3`, and `csv`. Read-only analytical SQL queries (`JOIN`, `GROUP BY`) and CSV export.
  - `service.py` (Owner: Mohamed Alaa `@N0T-YUJI`): Imports `models` and `database`. Enforces all business rules, eligibility checks, auto-expiration, and FEFO allocation.
  - `app.py` (Owner: Mohamed Farid `@mofarid533-rgb`): Uses `service.py` for operations and `reports.py` for analytics. It imports `database.py` only to initialize the schema once at startup; UI actions do not issue database SQL directly.

---

## 2. Database Schema Contract (3 Tables, 21 Exact Columns)

### Table 1: `donors` (7 columns)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `donor_id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| `name` | `TEXT` | `NOT NULL` (non-empty); `service.register_donor` accepts this value as `full_name` |
| `age` | `INTEGER` | `NOT NULL` |
| `weight` | `REAL` | `NOT NULL` |
| `blood_type` | `TEXT` | `NOT NULL` — one of: `'A+'`, `'A-'`, `'B+'`, `'B-'`, `'AB+'`, `'AB-'`, `'O+'`, `'O-'` |
| `phone` | `TEXT` | `NOT NULL` (non-empty) |
| `last_donation_date` | `TEXT` | Nullable `YYYY-MM-DD`; auto-updated when a donation is recorded |

### Table 2: `blood_units` (7 columns)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `unit_id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| `donor_id` | `INTEGER` | `NOT NULL`, FK -> `donors(donor_id)` |
| `blood_type` | `TEXT` | `NOT NULL` (must match donor's `blood_type`) |
| `collection_date` | `TEXT` | `NOT NULL` (`YYYY-MM-DD`) |
| `expiry_date` | `TEXT` | `NOT NULL` (`YYYY-MM-DD` = `collection_date + 35 days`) |
| `status` | `TEXT` | `NOT NULL` — exact UPPERCASE enums: `'AVAILABLE'`, `'ISSUED'`, `'EXPIRED'` |
| `request_id` | `INTEGER` | Nullable FK -> `blood_requests(request_id)` (set when `'ISSUED'`) |

### Table 3: `blood_requests` (7 columns)
| Column | Type | Constraints / Notes |
| :--- | :--- | :--- |
| `request_id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| `hospital_name` | `TEXT` | `NOT NULL` (non-empty) |
| `blood_type` | `TEXT` | `NOT NULL` (valid 8 blood types) |
| `units_needed` | `INTEGER` | `NOT NULL` (`> 0`) |
| `units_fulfilled` | `INTEGER` | `NOT NULL DEFAULT 0` |
| `status` | `TEXT` | `NOT NULL` — exact UPPERCASE enums: `'PENDING'`, `'PARTIAL'`, `'FULFILLED'` |
| `request_date` | `TEXT` | `NOT NULL` (`YYYY-MM-DD`) |

---

## 3. Business Logic Rules (`service.py`)
1. **Validation (`ValidationError`):**
   - `blood_type` must be in `{"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}`.
   - `register_donor`'s `full_name` argument, `phone`, and `hospital_name` must be non-empty strings after `.strip()`; the donor name is stored in `donors.name`.
   - Dates must follow `YYYY-MM-DD`.
2. **Donor Eligibility:**
   - `18 <= age <= 65`
   - `weight >= 50.0` (kg)
   - **90-Day Cooldown:** If `last_donation_date` is present, at least `90` days must have passed before donating again.
3. **Donation Recording & Shelf Life:**
   - Validating a donation checks the 90-day cooldown against `collection_date`.
   - `expiry_date` is calculated automatically as `collection_date + 35 days`.
   - Inserts a new unit into `blood_units` with `status = 'AVAILABLE'`, `request_id = None`, and `blood_type = donor.blood_type`, then updates `donors.last_donation_date = collection_date`.
4. **Auto-Expiration:**
   - Before checking inventory or fulfilling requests, any unit with `status = 'AVAILABLE'` and `expiry_date <= today_str` is updated to `status = 'EXPIRED'`.
5. **Hospital Request & FEFO Allocation:**
   - Invalid inputs (`units_needed <= 0`, empty `hospital_name`, invalid `blood_type`) raise `ValidationError`.
   - Valid requests are saved initially as `'PENDING'` with `units_fulfilled = 0`.
   - Allocation uses **Exact blood-type matching** (only units whose `blood_type` exactly matches the requested `blood_type` are allocated).
   - Available non-expired units (`expiry_date > today_str`) of the requested `blood_type` are selected ordered by `expiry_date ASC, unit_id ASC` (**FEFO** — First-Expired, First-Out).
   - Units are allocated atomically via `database.allocate_units_atomic`:
     - `units_fulfilled == units_needed` -> `'FULFILLED'`
     - `0 < units_fulfilled < units_needed` -> `'PARTIAL'`
     - `units_fulfilled == 0` -> `'PENDING'` (low/zero inventory NEVER raises `ValidationError`).
6. **Low Stock Alert:**
   - Any blood type with `< 5` valid `'AVAILABLE'` units triggers a low-stock alert.

---

## 4. Required Public Functions in `service.py` (For `app.py`)
- `register_donor(full_name: str, age: int, weight: float, blood_type: str, phone: str, last_donation_date: str | None = None) -> Donor`
- `record_donation(donor_id: int, collection_date: str | None = None) -> BloodUnit`
- `create_and_fulfill_request(hospital_name: str, blood_type: str, units_needed: int, request_date: str | None = None) -> BloodRequest`
- `list_donors() -> list[Donor]`
- `list_units(blood_type: str | None = None, status: str | None = None) -> list[BloodUnit]`
- `list_requests(status: str | None = None) -> list[BloodRequest]`
- `get_low_stock_alerts(threshold: int = 5) -> list[dict]`
- `expire_outdated_units(today_str: str | None = None) -> int`

---

## 5. Reports and CSV Contract (`reports.py`)

All report functions accept an optional `conn=None`. When a connection is supplied, the caller owns it; otherwise the report opens a connection with `database.get_connection()` and closes it. Reports are read-only. Date filters use strict `YYYY-MM-DD` strings, and integer windows/thresholds must be non-negative integers (booleans are invalid).

| Function | Returned fields |
| :--- | :--- |
| `report_valid_stock_by_blood_type(conn=None, today_str=None)` | One row per blood type: `blood_type`, `remaining_units`, `consumed_units`, `expired_units`, `total_units`. Past-expiry rows still stored as `AVAILABLE` are counted as expired without changing the database. |
| `report_low_stock_alerts(conn=None, today_str=None, threshold=5)` | `blood_type`, `available_units`, `threshold` for types whose valid remaining stock is below the threshold. |
| `report_expiring_soon(conn=None, today_str=None, days=7)` | `unit_id`, `blood_type`, `donor_name`, `donation_date`, `expiry_date`, `days_remaining`. |
| `report_requests_by_status(conn=None)` | One row for each request status: `status`, `requests_count`, including zero counts. |
| `report_hospital_consumption(conn=None)` | One row per request: `request_id`, `hospital_name`, `blood_type`, `request_date`, `requested_units`, `consumed_units`, `remaining_units`, `status`. Consumption is derived from linked `blood_units` with status `ISSUED`. |
| `report_unfulfilled_requests(conn=None, today_str=None)` | Open requests with `request_id`, `hospital_name`, `blood_type`, `units_needed`, `consumed_units`, `units_remaining`, `status`, `request_date`, and `available_same_type`. |

`export_report_to_csv(rows, filepath, fieldnames=None)` writes UTF-8 CSV, creates parent directories, and writes headers for empty reports when `fieldnames` are provided.
