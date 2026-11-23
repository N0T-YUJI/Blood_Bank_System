# 🩸 Blood Bank Manager (LifeLink)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Database](https://img.shields.io/badge/Database-SQLite-lightgrey)
![UI](https://img.shields.io/badge/UI-Gradio-orange)
![Architecture](https://img.shields.io/badge/Architecture-3--Tier-green)

## 📖 Project Description

**LifeLink (Blood Bank Manager)** is a 3-tier information system designed to streamline blood bank operations, donor eligibility tracking, blood unit inventory management, and urgent hospital request fulfillment. Built with **Python**, **SQLite**, and **Gradio**, the system prevents expired blood unit issuance, enforces mandatory donor recovery periods, and automates compatible blood matching.

- **Course:** Information Systems
- **University / Faculty:** `[TODO: University & Faculty Name]`
- **Academic Year:** 2026/2027

---

## ✨ Features

- **Donor Management & Eligibility Check:** Register donors with blood type, contact details, and donation history, automatically verifying eligibility before recording new donations.
- **Blood Inventory Tracking:** Real-time stock monitoring categorized by blood type (`A+`, `A-`, `B+`, `B-`, `AB+`, `AB-`, `O+`, `O-`) with automatic expiration tracking.
- **Smart Blood Matching & Issuance:** Matches hospital blood requests against compatible available units (including `O-` universal donor support) and issues the oldest valid units first (**FIFO**).
- **Automated Low-Stock Alerts:** Flags critical blood types when available stock drops below the safety threshold (`< 5` units) and warns about units nearing expiration.
- **CSV Reporting & Export:** Export stock summaries and transaction reports to `.csv` format for administrative review.

---

## 🏗️ Architecture

The application follows a clean **3-Tier Architecture** separating presentation, business logic, and data persistence into distinct modules:

1. **UI Tier (`app.py`):** Built using **Gradio**, providing interactive tabs for Donor Registration & Eligibility, Stock Board, and Hospital Requests, along with user-friendly error (`gr.Error`), warning (`gr.Warning`), and confirmation (`gr.Info`) notifications.
2. **Logic Tier (`service.py`, `models.py`):** Implements Object-Oriented domain models (`Donor`, `BloodUnit`, `BloodRequest`) and `[TODO: Service class/module details]` to enforce business rules, validate inputs, and raise custom `ValidationError` exceptions.
3. **Data Tier (`database.py`, `db/schema.sql`, `db/seed.sql`):** Manages SQLite database connections, schema creation, foreign key constraints, sample data seeding, and parameterized SQL CRUD/aggregation queries.

### Project Structure

```text
Blood_Bank_System/
├── app.py                  # UI Tier: Gradio web interface and event handlers
├── service.py              # Logic Tier: Business rules, matching logic, and ValidationError
├── models.py               # Logic Tier: OOP domain classes (Donor, BloodUnit, BloodRequest)
├── database.py             # Data Tier: SQLite connection and CRUD/query operations
├── test_console.py         # Automated console test cases (valid & invalid scenarios)
├── db/
│   ├── schema.sql          # SQLite DDL script (tables, primary/foreign keys, constraints)
│   └── seed.sql            # Initial sample data (donors, blood units, requests)
├── diagrams/               # UML & DFD system design diagrams
│   ├── use_case_diagram.png
│   ├── activity_diagram.png
│   ├── sequence_diagram.png
│   └── dfd_diagram.png
└── README.md               # Project documentation
```

---

## ⚖️ Business Rules

All core domain rules are strictly enforced inside the **Logic Tier** (`service.py`) before any data is committed:

1. **90-Day Donation Cooldown:** Donors must wait at least **90 days** since their `last_donation` date before donating again; earlier attempts are rejected with a `ValidationError`.
2. **35-Day Shelf Life:** Every collected blood unit automatically receives an expiration date set to **35 days** after its `collected` date. Expired units are excluded from matching and removed from active stock.
3. **FIFO Issuance (First-In, First-Out):** When fulfilling a hospital request, the system prioritizes issuing the **oldest valid (unexpired) units** first to minimize wastage.
4. **Blood-Type Compatibility:** Matching follows medical blood compatibility rules (e.g., `O-` can fulfill any blood type request).
5. **Low-Stock Alert:** Any blood type with fewer than **5 available units** triggers a critical stock alert on the stock dashboard.
6. **Donor Health Criteria:** Donors must be between **18 and 65 years old** and weigh **50 kg or more** to be eligible (`[TODO: Confirm if R4–R8 extra rules are implemented]`).

---

## 🚀 How to Install and Run

### Prerequisites
- Python 3.10 or higher installed on your machine.

### Installation & Launch
1. **Clone the repository:**
   ```bash
   git clone [https://github.com/N0T-YUJI/Blood_Bank_System.git](https://github.com/N0T-YUJI/Blood_Bank_System.git)
   cd Blood_Bank_System
   ```

2. **Install required dependencies:**
   ```bash
   pip install gradio
   ```

3. **Initialize the database:**
   `[TODO: Add database initialization steps if not auto-initialized on startup]`

4. **Run the application:**
   ```bash
   python app.py
   ```
   Open the local URL displayed in the terminal (usually `http://127.0.0.1:7860`) in your browser.

---

## 🧪 How to Run Tests

To verify that all business rules, edge cases, and database operations work properly, run the console test suite:

```bash
python test_console.py
```

**Included Test Cases:**
- Rejecting a donor attempting to donate less than 90 days after their last donation.
- Ensuring expired blood units (older than 35 days) are never matched or issued.
- Verifying `O-` universal compatibility and FIFO unit selection on hospital requests.
- `[TODO: Add any additional console test cases written in test_console.py]`

---

## 📊 Diagrams

System architecture and workflows are documented through four UML/DFD diagrams located in the `diagrams/` folder:

1. **Use Case Diagram (`diagrams/use_case_diagram.png`):** Models interactions between `Lab technician`, `Hospital nurse`, and `Donor coordinator` across 8 system use cases.
2. **Activity Diagram (`diagrams/activity_diagram.png`):** Illustrates the end-to-end `Record donation` workflow across the UI, Logic, and Data swimlanes, including validation error paths.
3. **Sequence Diagram (`diagrams/sequence_diagram.png`):** Details object interactions and `alt` branching between `User`, `UI (Gradio)`, `Service`, and `Database`.
4. **Data Flow Diagram (`diagrams/dfd_diagram.png`):** Maps data movement between external entities (`E1–E3`), core processes (`P1–P4`), and data stores (`D1–D3`).

---

## 📸 Screenshots

`[TODO: Add screenshots of the running Gradio UI]`

---

## 👥 Team

| # | Name | GitHub Username | Role / Assigned Tier |
| :-: | :--- | :--- | :--- |
| 1 | Mohamed Alaa | `@N0T-YUJI` | `[TODO: Assigned Tier]` |
| 2 | Mohamed Mahmoud Hassan | `@mohamed7-code` | Reports, CSV export, tests, diagrams, README, demo video |
| 3 | Mohamed Farid | `[TODO: @github_user]` | `[TODO: Assigned Tier]` |
| 4 | Mohamed Arabi Farag | `[TODO: @github_user]` | `[TODO: Assigned Tier]` |
| 5 | Mohamed Abdelnaby | `[TODO: @github_user]` | `[TODO: Assigned Tier]` |
