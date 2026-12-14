# #09 Blood Bank Manager (LifeLink)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Database](https://img.shields.io/badge/Database-SQLite3-green)
![UI](https://img.shields.io/badge/UI-Tkinter-orange)

A three-tier desktop application for managing blood bank operations, built with **Python**, **SQLite3**, and a **Tkinter** graphical interface. The system streamlines donor registration, eligibility verification, blood donation tracking, inventory management, hospital blood requests with exact-match FEFO allocation, and analytical reporting with CSV export.

---

## Key Features

- **Donor Management & Eligibility Validation:** Registers donors (`full_name` parameter mapped to `donors.name`, `age`, `weight`, `blood_type`, `phone`) and enforces medical rules (`18 <= age <= 65`, `weight >= 50.0 kg`, valid blood types, and a **90-day cooldown** between donations).
- **Donation Tracking & Auto-Expiration:** Automatically calculates unit expiry (`collection_date + 35 days`) and marks outdated `'AVAILABLE'` units (`expiry_date <= today`) as `'EXPIRED'` prior to inventory checks or allocations.
- **Hospital Requests & Exact-Match FEFO Allocation:** Fulfills blood requests using **Exact Blood-Type Matching** and **FEFO (First-Expired, First-Out)** ordering (`expiry_date ASC, unit_id ASC`) inside atomic transactions (`BEGIN IMMEDIATE`):
  - `FULFILLED`: All requested units allocated (`units_fulfilled == units_needed`).
  - `PARTIAL`: Partial stock available (`0 < units_fulfilled < units_needed`).
  - `PENDING`: Zero stock available (`units_fulfilled == 0`; never raises `ValidationError` on low/zero stock).
- **Low-Stock Alerts:** Flags any blood type with fewer than **5** valid `'AVAILABLE'` units (`threshold = 5`).
- **Analytical Dashboard & CSV Export:** The Reports tab displays inventory by blood type, request totals by status, expiring units, and hospital consumption by request. The CSV selector exports six reports, including unfulfilled hospital requests and low-stock alerts.

---

## Project Architecture & Module Responsibilities

The project follows a strict 3-tier architecture (see `CONTRACT.md` for full interface specifications):

```text
Blood_Bank_System/
├── app.py                   # Tkinter desktop GUI (initializes database at startup; uses service/reports)
├── service.py               # Business rules, eligibility checks, auto-expiry, FEFO allocation
├── reports.py               # Analytical SQL queries & CSV export
├── database.py              # SQLite connection, schema init, CRUD, atomic transactions
├── models.py                 # Domain classes (Donor, BloodUnit, BloodRequest) & ValidationError
├── test_console.py          # Automated console test suite
├── CONTRACT.md            # Team API, schema, and business rules contract
├── db/
│   ├── schema.sql           # Relational schema (donors, blood_units, blood_requests)
│   └── seed.sql             # Sample initial dataset
├── 09_Blood_Bank_Presentation.pptx # Project presentation deck
├── 09_Blood_Bank_Documentation.docx # Complete technical documentation
└── diagrams/
    ├── erd_diagram.png       # Database entity-relationship diagram
    ├── use_case_diagram.png # System Use Case Diagram
    ├── activity_diagram.png # Donation & Request Activity Diagram
    ├── dfd_diagram.png      # Data Flow Diagram (Level 0 & Level 1)
    └── sequence_diagram.png # Sequence Diagram (Donation & FEFO Request Flows)
```

---

## Database Schema Overview

1. **`donors`**: `donor_id`, `name`, `age`, `weight`, `blood_type`, `phone`, `last_donation_date`
2. **`blood_units`**: `unit_id`, `donor_id`, `blood_type`, `collection_date`, `expiry_date`, `status` (`AVAILABLE`, `ISSUED`, `EXPIRED`), `request_id`
3. **`blood_requests`**: `request_id`, `hospital_name`, `blood_type`, `units_needed`, `units_fulfilled`, `status` (`PENDING`, `PARTIAL`, `FULFILLED`), `request_date`

---

## Setup & Running Instructions

1. **Clone or download the repository:**
   ```bash
   git clone [https://github.com/N0T-YUJI/Blood_Bank_System.git](https://github.com/N0T-YUJI/Blood_Bank_System.git)
   cd Blood_Bank_System
   ```

2. **Initialize the SQLite database (with sample seed data):**
   ```bash
   python -c "import database; database.init_db(with_seed=True)"
   ```

3. **Run the console test suite:**
   ```bash
   python test_console.py
   ```

   The current console suite contains 16 test scenarios covering donor rules, allocation, reporting, and CSV export.

4. **Launch the desktop application:**
   ```bash
   python app.py
   ```

   Add `--demo` to initialize sample records for a demonstration: `python app.py --demo`.

---

## Project Documentation

- [Complete technical documentation](09_Blood_Bank_Documentation.docx)
- [Project presentation deck](09_Blood_Bank_Presentation.pptx)

---

## System Diagrams

### Entity-Relationship Diagram
![ERD](diagrams/erd_diagram.png)

### Use Case Diagram
![Use Case Diagram](diagrams/use_case_diagram.png)

### Activity Diagram
![Activity Diagram](diagrams/activity_diagram.png)

### Data Flow Diagram (DFD)
![DFD](diagrams/dfd_diagram.png)

### Sequence Diagram
![Sequence Diagram](diagrams/sequence_diagram.png)

---

## Team Members & Roles

| # | Team Member | GitHub | Module / Responsibility |
| :- | :--- | :--- | :--- |
| 1 | **Mohamed Alaa** | [@N0T-YUJI](https://github.com/N0T-YUJI) | Team Lead — Business Logic & Integration (`service.py`, `CONTRACT.md`) |
| 2 | **Mohamed Arabi Farag** | [@mohammedaraby2007-cpu](https://github.com/mohammedaraby2007-cpu) | Database Layer (`database.py`, `db/schema.sql`, `db/seed.sql`) |
| 3 | **Mohamed Farid** | [@mofarid533-rgb](https://github.com/mofarid533-rgb) | Desktop GUI (`app.py`) |
| 4 | **Mohamed Abdelnaby** | [@mohamedabdelnabyatta-beep](https://github.com/mohamedabdelnabyatta-beep) | Analytical Reports & CSV Export (`reports.py`) |
| 5 | **Mohamed Mahmoud** | [@mohamed7-code](https://github.com/mohamed7-code) | Domain Models, Testing, Diagrams & Documentation (`models.py`, `test_console.py`, `diagrams/`, `README.md`) |
