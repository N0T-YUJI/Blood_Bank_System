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
- **Analytical Reports & CSV Export:** Generates SQL reports (`JOIN` / `GROUP BY`) for valid stock by blood type, units expiring soon, requests by status, and unfulfilled requests, with one-click CSV export.

---

## Project Architecture & Module Responsibilities

The project follows a strict 3-tier architecture (see `CONTRACT.md` for full interface specifications):

```text
Blood_Bank_System/
├── app.py                 # Tkinter desktop GUI (imports service, reports, models only)
├── service.py             # Business rules, eligibility checks, auto-expiry, FEFO allocation
├── reports.py             # Analytical SQL queries & CSV export
├── database.py            # SQLite connection, schema init, CRUD, atomic transactions
├── models.py              # Dataclasses (Donor, BloodUnit, BloodRequest) & ValidationError
├── test_console.py        # Automated console test suite (6 end-to-end tests)
├── CONTRACT.md            # Team API, schema, and business rules contract
├── db/
│   ├── schema.sql         # Relational schema (donors, blood_units, blood_requests)
│   └── seed.sql           # Sample initial dataset
└── diagrams/
    ├── architecture.png   # 3-Tier System Architecture Diagram
    ├── erd.png            # Entity-Relationship Diagram (3 tables, 21 columns)
    ├── dfd.png            # Data Flow Diagram (Level 0 & Level 1)
    └── sequence.png       # Sequence Diagram (Donation & FEFO Request Flows)
