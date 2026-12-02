# #09 Blood Bank Manager

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Database](https://img.shields.io/badge/Database-SQLite-green.svg)
![UI](https://img.shields.io/badge/UI-Tkinter-orange.svg)

A three-tier desktop application for managing blood bank operations, built with **Python**, **SQLite**, and a **Tkinter** desktop interface. The system streamlines donor registration, eligibility verification, blood donation tracking, inventory management, hospital blood requests, and analytical reporting with CSV export.

---

## Key Features

- **Donor Management:** Register new donors and maintain accurate contact, blood type, age, weight, and last donation date records.
- **Donation Recording & Validation:** Automatically verifies donor eligibility (minimum age/weight requirements and 90-day waiting period since the last donation) before adding new blood units with a 35-day shelf life.
- **Blood Inventory Tracking:** Real-time stock monitoring across all 8 ABO/Rh blood types with automatic low-stock threshold alerts (`< 5` available units).
- **Blood Request Processing:** Handles hospital blood requests using compatible blood types (FIFO), updating request status (`PENDING`, `PARTIAL`, `FULFILLED`) and unit statuses (`AVAILABLE`, `ISSUED`, `EXPIRED`).
- **Reports & CSV Export:** Interactive reporting tab displaying filtered records in a Tkinter `Treeview` table with one-click export to `.csv` files.
- **User Feedback & Alerts:** Clear desktop notifications powered by `tkinter.messagebox` (`showerror`, `showwarning`, and `showinfo`) for validation errors, low-stock warnings, and successful operations.

---

## System Architecture

The application follows a clean **3-Tier Architecture**:

1. **Presentation Layer (UI):** Built with Python's standard **Tkinter** library, providing a tabbed desktop interface (`Treeview` tables, input forms, file save dialogs, and `messagebox` alerts).
2. **Business Logic Layer (Service):** Handles eligibility rules (e.g., 90-day donation interval), inventory calculations, request allocation, and input validation.
3. **Data Access Layer (Database):** Uses **SQLite** (`database.py`, `db/schema.sql`, `db/seed.sql`) for lightweight, relational persistence of donors, blood units, and blood requests.

---

## Project Structure

```text
Blood_Bank_System/
├── app.py                  # Tkinter desktop interface with tabs
├── models.py               # Domain entities (Donor, BloodUnit, BloodRequest) & ValidationError
├── service.py              # Business logic, validation rules, and workflows
├── database.py             # SQLite connection and CRUD operations
├── reports.py              # Analytical queries and CSV export helpers
├── test_console.py         # Console test suite for business rules and workflows
├── db/                     # SQL schema and seed scripts
│   ├── schema.sql
│   └── seed.sql
├── diagrams/               # System design and UML/DFD diagrams
│   ├── use_case_diagram.png
│   ├── activity_diagram.png
│   ├── sequence_diagram.png
│   └── dfd_diagram.png
└── README.md               # Project documentation
```

---

## Installation & Running

> **Note:** `Tkinter` and `sqlite3` come pre-installed with standard Python distributions on Windows, so no external GUI packages are required.

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/N0T-YUJI/Blood_Bank_System.git](https://github.com/N0T-YUJI/Blood_Bank_System.git)
   cd Blood_Bank_System
   ```

2. **Initialize the database (if not created automatically on startup):**
   ```bash
   python database.py
   ```

3. **Run the application:**
   ```bash
   python app.py
   ```
   The **Tkinter** desktop application window will open directly on your machine.

---

## System Diagrams

### 1. Use Case Diagram
![Use Case Diagram](diagrams/use_case_diagram.png)

### 2. Activity Diagram
![Activity Diagram](diagrams/activity_diagram.png)

### 3. Sequence Diagram
![Sequence Diagram](diagrams/sequence_diagram.png)

### 4. Data Flow Diagram (DFD)
![Data Flow Diagram](diagrams/dfd_diagram.png)

---

## Team Members

| # | Name | GitHub Username | Role |
| :-: | :--- | :--- | :--- |
| 1 | Mohamed Alaa | `@N0T-YUJI` | Logic (Backend & Integration Lead) |
| 2 | Mohamed Mahmoud Hassan | `@mohamed7-code` | Reports, CSV export, tests, diagrams, README, demo video |
| 3 | Mohamed Farid | `@mofarid533-rgb` | UI Tier Lead (Tinter UI) |
| 4 | Mohamed Arabi Farag | `@mohammedaraby2007-cpu` | Database Lead (responsible for building and operating the Data Tier for the SQLite database)|
| 5 | Mohamed Abdelnaby | `@mohamedabdelnabyatta-beep` | Reports & CSV Export |
