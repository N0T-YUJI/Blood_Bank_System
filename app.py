import argparse
import re
import sys
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import date

from models import ValidationError

try:
    import database
    import reports
    import service
except ImportError as e:
    print("Cannot start: failed to import database, reports, or service module.", file=sys.stderr)
    print("Details:", e, file=sys.stderr)
    sys.exit(1)

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
UNIT_STATUSES = ["AVAILABLE", "ISSUED", "EXPIRED"]
REQUEST_STATUSES = ["PENDING", "PARTIAL", "FULFILLED"]
LOW_STOCK_LIMIT = 5

ROW_EVEN_BG = "#ffffff"
ROW_ODD_BG = "#f3f5f8"

STATUS_FOREGROUND = {
    "AVAILABLE": "#1b5e20",
    "ISSUED": "#0d47a1",
    "EXPIRED": "#b3261e",
    "FULFILLED": "#1b5e20",
    "PARTIAL": "#b45309",
    "PENDING": "#b3261e",
}

REPORT_SPECS = {
    "Inventory by Blood Type": {
        "key": "valid_stock",
        "fieldnames": [
            "blood_type",
            "remaining_units",
            "consumed_units",
            "expired_units",
            "total_units",
        ],
        "default_filename": "inventory_by_blood_type.csv",
    },
    "Expiring Soon Units": {
        "key": "expiring_soon",
        "fieldnames": [
            "unit_id",
            "blood_type",
            "donor_name",
            "donation_date",
            "expiry_date",
            "days_remaining",
        ],
        "default_filename": "expiring_soon_units.csv",
    },
    "Hospital Requests by Status": {
        "key": "requests_by_status",
        "fieldnames": ["status", "requests_count"],
        "default_filename": "requests_by_status.csv",
    },
    "Hospital Consumption by Request": {
        "key": "hospital_consumption",
        "fieldnames": [
            "request_id",
            "hospital_name",
            "blood_type",
            "request_date",
            "requested_units",
            "consumed_units",
            "remaining_units",
            "status",
        ],
        "default_filename": "hospital_consumption.csv",
    },
    "Unfulfilled Hospital Requests": {
        "key": "unfulfilled_requests",
        "fieldnames": [
            "request_id",
            "hospital_name",
            "blood_type",
            "units_needed",
            "consumed_units",
            "units_remaining",
            "status",
            "request_date",
            "available_same_type",
        ],
        "default_filename": "unfulfilled_hospital_requests.csv",
    },
    "Low Stock Alerts": {
        "key": "low_stock",
        "fieldnames": ["blood_type", "available_units", "threshold"],
        "default_filename": "low_stock_alerts.csv",
    },
}


def report_error(e):
    traceback.print_exc()
    messagebox.showerror(
        "Database error",
        "The operation failed. Details were printed in the console.",
    )


def safe_refresh(*refreshers):
    try:
        for refresh in refreshers:
            refresh()
    except Exception:
        traceback.print_exc()
        messagebox.showerror(
            "Refresh failed",
            "Could not load data from the database. "
            "Details were printed in the console.",
        )
        return


def date_or_none(text):
    text = text.strip()
    return text or None


def clear_tree(tree):
    for item in tree.get_children():
        tree.delete(item)


def configure_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")

    bg_app = "#f6f7f9"
    fg_text = "#1f2937"
    accent = "#a61c24"
    accent_hover = "#8b1e24"
    heading_bg = "#e9edf2"

    root.configure(background=bg_app)
    style.configure(".", font=("Segoe UI", 10), background=bg_app, foreground=fg_text)
    style.configure("TFrame", background=bg_app)
    style.configure("TLabel", background=bg_app, foreground=fg_text, font=("Segoe UI", 10))
    style.configure("TLabelframe", background=bg_app, borderwidth=1, relief="solid")
    style.configure(
        "TLabelframe.Label",
        background=bg_app,
        foreground="#8b1e24",
        font=("Segoe UI", 10, "bold"),
    )
    style.configure("TEntry", fieldbackground="#ffffff", padding=4)
    style.configure("TCombobox", fieldbackground="#ffffff", padding=4)
    style.configure(
        "TButton",
        font=("Segoe UI", 9, "bold"),
        padding=(10, 5),
        background="#e5e7eb",
        foreground=fg_text,
    )
    style.map(
        "TButton",
        background=[("active", "#d1d5db"), ("pressed", "#cbd5e1")],
    )
    style.configure(
        "Primary.TButton",
        font=("Segoe UI", 9, "bold"),
        padding=(12, 5),
        background=accent,
        foreground="#ffffff",
    )
    style.map(
        "Primary.TButton",
        background=[("active", accent_hover), ("pressed", "#6f151b")],
        foreground=[("active", "#ffffff")],
    )
    style.configure("TNotebook", background=bg_app, tabmargins=(6, 6, 6, 0))
    style.configure(
        "TNotebook.Tab",
        font=("Segoe UI", 10, "bold"),
        padding=(14, 6),
        background="#e2e6ec",
        foreground="#374151",
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#ffffff"), ("active", "#edf0f5")],
        foreground=[("selected", "#8b1e24")],
    )
    style.configure(
        "Treeview",
        font=("Segoe UI", 10),
        rowheight=26,
        background=ROW_EVEN_BG,
        fieldbackground=ROW_EVEN_BG,
        foreground=fg_text,
    )
    style.configure(
        "Treeview.Heading",
        font=("Segoe UI", 10, "bold"),
        background=heading_bg,
        foreground=fg_text,
        padding=(6, 5),
    )
    style.map(
        "Treeview",
        background=[("selected", "#dce6f2")],
        foreground=[("selected", "#111827")],
    )


def configure_tree_tags(tree):
    tree.tag_configure("even", background=ROW_EVEN_BG)
    tree.tag_configure("odd", background=ROW_ODD_BG)
    for status_name, fg_color in STATUS_FOREGROUND.items():
        tree.tag_configure(status_name, foreground=fg_color)


def row_tags_for(index, status=None):
    stripe = "even" if index % 2 == 0 else "odd"
    if status and status in STATUS_FOREGROUND:
        return (stripe, status)
    return (stripe,)


def build_table(parent, columns, height=8):
    holder = ttk.Frame(parent)
    tree = ttk.Treeview(
        holder,
        columns=[c[0] for c in columns],
        show="headings",
        height=height,
    )
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center")
    configure_tree_tags(tree)
    scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return holder, tree


class RefreshableTab(ttk.Frame):

    def _refresh_data(self):
        raise NotImplementedError

    def refresh(self):
        try:
            self._refresh_data()
        except Exception:
            traceback.print_exc()
            messagebox.showerror(
                "Refresh failed",
                "Could not load data from the database. "
                "Details were printed in the console.",
            )
            return


class DonorTab(RefreshableTab):

    def __init__(self, parent, on_change):
        super().__init__(parent, padding=12)
        self.on_change = on_change
        self.name_var = tk.StringVar()
        self.age_var = tk.StringVar()
        self.weight_var = tk.StringVar()
        self.type_var = tk.StringVar()
        self.phone_var = tk.StringVar()
        self.last_var = tk.StringVar()

        self.search_var = tk.StringVar()
        self.filter_type_var = tk.StringVar(value="ALL")
        self._suppress_filter_events = False

        form = ttk.LabelFrame(self, text="New Donor", padding=10)
        form.pack(fill="x")
        rows = [
            ("Name", ttk.Entry(form, textvariable=self.name_var)),
            ("Age", ttk.Entry(form, textvariable=self.age_var)),
            ("Weight (kg)", ttk.Entry(form, textvariable=self.weight_var)),
            (
                "Blood Type",
                ttk.Combobox(
                    form,
                    textvariable=self.type_var,
                    values=BLOOD_TYPES,
                    state="readonly",
                ),
            ),
            ("Phone", ttk.Entry(form, textvariable=self.phone_var)),
            (
                "Last Donation (YYYY-MM-DD, optional)",
                ttk.Entry(form, textvariable=self.last_var),
            ),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=4)
            widget.grid(row=i, column=1, sticky="ew", pady=4, padx=8)
        form.columnconfigure(1, weight=1)
        ttk.Button(
            form,
            text="Register Donor",
            style="Primary.TButton",
            command=self.on_register,
        ).grid(row=len(rows), column=1, sticky="e", pady=8)

        filter_bar = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(12, 6))
        ttk.Label(
            filter_bar, text="Registered Donors", font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        ttk.Label(filter_bar, text="Search (name/phone):").pack(side="left", padx=(18, 4))
        self.search_entry = ttk.Entry(filter_bar, textvariable=self.search_var, width=22)
        self.search_entry.pack(side="left", padx=4)

        ttk.Label(filter_bar, text="Blood Type:").pack(side="left", padx=(12, 4))
        self.filter_type_box = ttk.Combobox(
            filter_bar,
            textvariable=self.filter_type_var,
            values=["ALL"] + BLOOD_TYPES,
            state="readonly",
            width=7,
        )
        self.filter_type_box.pack(side="left", padx=4)

        ttk.Button(
            filter_bar, text="Clear", command=self.clear_filters
        ).pack(side="left", padx=(8, 0))

        columns = (
            ("id", "ID", 50),
            ("name", "Name", 170),
            ("age", "Age", 60),
            ("weight", "Weight", 70),
            ("type", "Blood Type", 90),
            ("phone", "Phone", 120),
            ("last", "Last Donation", 110),
        )
        self.table, self.tree = build_table(self, columns)
        self.table.pack(fill="both", expand=True)

        self.search_var.trace_add("write", self._on_filter_changed)
        self.filter_type_var.trace_add("write", self._on_filter_changed)

    def _on_filter_changed(self, *_args):
        if self._suppress_filter_events:
            return
        self.refresh()

    def clear_filters(self):
        self._suppress_filter_events = True
        try:
            self.search_var.set("")
            self.filter_type_var.set("ALL")
        finally:
            self._suppress_filter_events = False
        self.refresh()

    def _refresh_data(self):
        clear_tree(self.tree)
        query = self.search_var.get().strip().lower()
        blood_filter = self.filter_type_var.get().strip()

        donors = service.list_donors()
        filtered = []
        for d in donors:
            if blood_filter and blood_filter != "ALL" and d.blood_type != blood_filter:
                continue
            if query:
                name_match = query in (d.name or "").lower()
                phone_match = query in (d.phone or "").lower()
                if not (name_match or phone_match):
                    continue
            filtered.append(d)

        for idx, d in enumerate(filtered):
            self.tree.insert(
                "",
                "end",
                values=(
                    d.donor_id,
                    d.name,
                    d.age,
                    d.weight,
                    d.blood_type,
                    d.phone or "-",
                    d.last_donation_date or "-",
                ),
                tags=row_tags_for(idx),
            )

    def on_register(self):
        try:
            age = int(self.age_var.get())
            weight = float(self.weight_var.get())
        except ValueError:
            messagebox.showerror("Error", "Age and weight must be numbers")
            return
        if not self.type_var.get():
            messagebox.showerror("Error", "Choose a blood type")
            return
        try:
            service.register_donor(
                self.name_var.get(),
                age,
                weight,
                self.type_var.get(),
                self.phone_var.get(),
                date_or_none(self.last_var.get()),
            )
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        messagebox.showinfo("Done", "Donor registered")
        for v in (
            self.name_var,
            self.age_var,
            self.weight_var,
            self.type_var,
            self.phone_var,
            self.last_var,
        ):
            v.set("")
        self.on_change()


class DonationTab(RefreshableTab):

    def __init__(self, parent, on_change):
        super().__init__(parent, padding=12)
        self.on_change = on_change
        self.search_var = tk.StringVar()
        self.date_var = tk.StringVar(value=str(date.today()))
        self.info_var = tk.StringVar(value="No donor selected")
        self.donors = []
        self.last_search = ""

        form = ttk.LabelFrame(self, text="Record Donation", padding=10)
        form.pack(fill="x")
        ttk.Label(form, text="Search by name or phone").grid(row=0, column=0, sticky="w")
        search = ttk.Entry(form, textvariable=self.search_var)
        search.grid(row=0, column=1, sticky="ew", padx=8)
        search.bind("<KeyRelease>", self.on_search)
        ttk.Label(form, text="Donation Date (YYYY-MM-DD)").grid(
            row=1, column=0, sticky="w", pady=4
        )
        ttk.Entry(form, textvariable=self.date_var).grid(
            row=1, column=1, sticky="ew", padx=8, pady=4
        )
        ttk.Label(form, textvariable=self.info_var).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=6
        )
        ttk.Button(
            form,
            text="Record Donation",
            style="Primary.TButton",
            command=self.on_donate,
        ).grid(row=3, column=1, sticky="e")
        form.columnconfigure(1, weight=1)

        ttk.Label(
            self, text="Pick a donor from the list", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(12, 4))
        self.listbox = tk.Listbox(
            self,
            height=9,
            exportselection=False,
            font=("Segoe UI", 10),
            background="#ffffff",
            foreground="#1f2937",
            selectbackground="#dce6f2",
            selectforeground="#111827",
            relief="solid",
            borderwidth=1,
        )
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

    def on_search(self, event=None):
        word = self.search_var.get().strip().lower()
        if word != self.last_search:
            self.refresh()

    def _refresh_data(self):
        word = self.search_var.get().strip().lower()
        self.last_search = word
        self.donors = [
            d
            for d in service.list_donors()
            if not word or word in d.name.lower() or word in (d.phone or "").lower()
        ]
        self.listbox.delete(0, "end")
        for d in self.donors:
            self.listbox.insert("end", f"{d.donor_id} - {d.name} - {d.blood_type}")
        self.info_var.set("No donor selected")

    def on_select(self, event=None):
        picked = self.listbox.curselection()
        if not picked:
            return
        d = self.donors[picked[0]]
        self.info_var.set(
            f"Donor: {d.name} - Blood Type: {d.blood_type} - "
            f"Last Donation: {d.last_donation_date or 'none'}"
        )

    def on_donate(self):
        picked = self.listbox.curselection()
        if not picked:
            messagebox.showerror("Error", "Choose a donor from the list")
            return
        donor = self.donors[picked[0]]
        try:
            unit = service.record_donation(
                donor.donor_id, date_or_none(self.date_var.get())
            )
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        messagebox.showinfo(
            "Done",
            f"Donation recorded. New unit {unit.blood_type} expires {unit.expiry_date}",
        )
        self.on_change()


class StockTab(RefreshableTab):

    def __init__(self, parent):
        super().__init__(parent, padding=12)
        self.filter_type = tk.StringVar()
        self.filter_status = tk.StringVar()
        self.alert_var = tk.StringVar()

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Blood Type").pack(side="left")
        type_box = ttk.Combobox(
            top,
            textvariable=self.filter_type,
            state="readonly",
            values=[""] + BLOOD_TYPES,
            width=6,
        )
        type_box.pack(side="left", padx=6)
        ttk.Label(top, text="Status").pack(side="left")
        status_box = ttk.Combobox(
            top,
            textvariable=self.filter_status,
            state="readonly",
            values=[""] + UNIT_STATUSES,
            width=12,
        )
        status_box.pack(side="left", padx=6)
        for box in (type_box, status_box):
            box.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        self.counts = ttk.Frame(self)
        self.counts.pack(fill="x", pady=8)
        self.count_labels = {}
        for blood_type in BLOOD_TYPES:
            label = ttk.Label(
                self.counts,
                text=f"{blood_type}: 0",
                font=("Segoe UI", 10, "bold"),
            )
            label.pack(side="left", padx=8)
            self.count_labels[blood_type] = label

        self.alert = ttk.Label(self, textvariable=self.alert_var, wraplength=880)
        self.alert.pack(anchor="w", pady=8)

        columns = (
            ("unit", "Unit ID", 70),
            ("type", "Blood Type", 90),
            ("collected", "Collected", 110),
            ("expiry", "Expiry Date", 110),
            ("status", "Status", 100),
            ("request", "Request ID", 90),
        )
        self.table, self.tree = build_table(self, columns, height=10)
        self.table.pack(fill="both", expand=True)

    def _refresh_data(self):
        clear_tree(self.tree)
        blood_type = self.filter_type.get() or None
        status = self.filter_status.get() or None
        for idx, u in enumerate(service.list_units(blood_type=blood_type, status=status)):
            self.tree.insert(
                "",
                "end",
                values=(
                    u.unit_id,
                    u.blood_type,
                    u.collection_date,
                    u.expiry_date,
                    u.status,
                    u.request_id if u.request_id else "-",
                ),
                tags=row_tags_for(idx, status=u.status),
            )
        counts = {bt: 0 for bt in BLOOD_TYPES}
        for unit in service.list_units(status="AVAILABLE"):
            counts[unit.blood_type] = counts.get(unit.blood_type, 0) + 1
        for bt, label in self.count_labels.items():
            count = counts.get(bt, 0)
            label.config(
                text=f"{bt}: {count}",
                foreground="#b3261e" if count < LOW_STOCK_LIMIT else "#1b5e20",
            )
        alerts = service.get_low_stock_alerts(LOW_STOCK_LIMIT)
        if alerts:
            text = (
                f"Low stock alert: less than {LOW_STOCK_LIMIT} available units in "
                + " - ".join(f"{a['blood_type']} ({a['available_units']})" for a in alerts)
            )
            self.alert_var.set(text)
            self.alert.config(foreground="#b3261e")
        else:
            self.alert_var.set(
                f"All blood types have {LOW_STOCK_LIMIT} or more available units"
            )
            self.alert.config(foreground="#1b5e20")


class RequestTab(RefreshableTab):

    def __init__(self, parent, on_change):
        super().__init__(parent, padding=12)
        self.on_change = on_change
        self.hospital_var = tk.StringVar()
        self.type_var = tk.StringVar()
        self.units_var = tk.StringVar()
        self.date_var = tk.StringVar(value=str(date.today()))

        self.search_var = tk.StringVar()
        self.filter_status_var = tk.StringVar(value="ALL")
        self._suppress_filter_events = False

        form = ttk.LabelFrame(self, text="New Hospital Request", padding=10)
        form.pack(fill="x")
        rows = [
            ("Hospital Name", ttk.Entry(form, textvariable=self.hospital_var)),
            (
                "Blood Type",
                ttk.Combobox(
                    form,
                    textvariable=self.type_var,
                    values=BLOOD_TYPES,
                    state="readonly",
                ),
            ),
            ("Units Needed", ttk.Entry(form, textvariable=self.units_var)),
            (
                "Request Date (YYYY-MM-DD)",
                ttk.Entry(form, textvariable=self.date_var),
            ),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=4)
            widget.grid(row=i, column=1, sticky="ew", pady=4, padx=8)
        form.columnconfigure(1, weight=1)
        ttk.Button(
            form,
            text="Process Request",
            style="Primary.TButton",
            command=self.on_create,
        ).grid(row=len(rows), column=1, sticky="e", pady=8)

        filter_bar = ttk.Frame(self)
        filter_bar.pack(fill="x", pady=(12, 6))
        ttk.Label(
            filter_bar, text="Hospital Requests", font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        ttk.Label(filter_bar, text="Search (hospital):").pack(side="left", padx=(18, 4))
        self.search_entry = ttk.Entry(filter_bar, textvariable=self.search_var, width=22)
        self.search_entry.pack(side="left", padx=4)

        ttk.Label(filter_bar, text="Status:").pack(side="left", padx=(12, 4))
        self.filter_status_box = ttk.Combobox(
            filter_bar,
            textvariable=self.filter_status_var,
            values=["ALL"] + REQUEST_STATUSES,
            state="readonly",
            width=12,
        )
        self.filter_status_box.pack(side="left", padx=4)

        ttk.Button(
            filter_bar, text="Clear", command=self.clear_filters
        ).pack(side="left", padx=(8, 0))

        columns = (
            ("id", "ID", 50),
            ("hospital", "Hospital", 170),
            ("type", "Blood Type", 90),
            ("needed", "Needed", 80),
            ("fulfilled", "Fulfilled", 80),
            ("status", "Status", 110),
            ("date", "Request Date", 110),
        )
        self.table, self.tree = build_table(self, columns, height=9)
        self.table.pack(fill="both", expand=True)

        self.search_var.trace_add("write", self._on_filter_changed)
        self.filter_status_var.trace_add("write", self._on_filter_changed)

    def _on_filter_changed(self, *_args):
        if self._suppress_filter_events:
            return
        self.refresh()

    def clear_filters(self):
        self._suppress_filter_events = True
        try:
            self.search_var.set("")
            self.filter_status_var.set("ALL")
        finally:
            self._suppress_filter_events = False
        self.refresh()

    def _refresh_data(self):
        clear_tree(self.tree)
        query = self.search_var.get().strip().lower()
        status_filter = self.filter_status_var.get().strip()
        target_status = None if status_filter in ("", "ALL") else status_filter

        requests = service.list_requests(status=target_status)
        if query:
            requests = [
                r for r in requests if query in (r.hospital_name or "").lower()
            ]

        for idx, r in enumerate(requests):
            self.tree.insert(
                "",
                "end",
                values=(
                    r.request_id,
                    r.hospital_name,
                    r.blood_type,
                    r.units_needed,
                    r.units_fulfilled,
                    r.status,
                    r.request_date,
                ),
                tags=row_tags_for(idx, status=r.status),
            )

    def on_create(self):
        try:
            needed = int(self.units_var.get())
        except ValueError:
            messagebox.showerror("Error", "Units needed must be a number")
            return
        if not self.type_var.get():
            messagebox.showerror("Error", "Choose a blood type")
            return
        day = date_or_none(self.date_var.get())
        if day is not None:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                messagebox.showerror(
                    "Error",
                    "Request date must be in YYYY-MM-DD format, for example 2026-12-03",
                )
                return
            try:
                request_day = date.fromisoformat(day)
            except ValueError:
                messagebox.showerror("Error", "Request date is not a valid calendar date")
                return
            if request_day < date.today():
                messagebox.showerror("Error", "Request date cannot be in the past")
                return
        try:
            request = service.create_and_fulfill_request(
                self.hospital_var.get(), self.type_var.get(), needed, day
            )
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        text = (
            f"Request {request.status}: {request.units_fulfilled} of "
            f"{request.units_needed} units issued"
        )
        try:
            low = [
                a
                for a in service.get_low_stock_alerts(LOW_STOCK_LIMIT)
                if a["blood_type"] == request.blood_type
            ]
        except Exception:
            traceback.print_exc()
            low = []
        if low:
            text += (
                f"\n\nLow stock: only {low[0]['available_units']} "
                f"{request.blood_type} unit(s) left."
            )
        if request.status == "FULFILLED" and not low:
            messagebox.showinfo("Request fulfilled", text)
        elif request.status == "FULFILLED":
            messagebox.showwarning("Fulfilled - low stock", text)
        else:
            messagebox.showwarning("Not fully issued", text)
        self.hospital_var.set("")
        self.units_var.set("")
        self.on_change()


class ReportsTab(RefreshableTab):

    def __init__(self, parent):
        super().__init__(parent, padding=12)
        self.days_var = tk.StringVar(value="7")
        self.report_choice_var = tk.StringVar(value="Inventory by Blood Type")
        self.expiring_summary_var = tk.StringVar(value="")

        toolbar = ttk.LabelFrame(self, text="Export & Refresh Reports", padding=10)
        toolbar.pack(fill="x", pady=(0, 10))

        ttk.Label(toolbar, text="Report to Export:").pack(side="left")
        self.report_selector = ttk.Combobox(
            toolbar,
            textvariable=self.report_choice_var,
            values=list(REPORT_SPECS.keys()),
            state="readonly",
            width=34,
        )
        self.report_selector.pack(side="left", padx=8)

        ttk.Button(
            toolbar,
            text="Export CSV",
            style="Primary.TButton",
            command=self.on_export_csv,
        ).pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Refresh Reports",
            command=self.refresh,
        ).pack(side="right")

        grid_area = ttk.Frame(self)
        grid_area.pack(fill="both", expand=True)
        grid_area.columnconfigure(0, weight=1)
        grid_area.columnconfigure(1, weight=1)
        grid_area.rowconfigure(0, weight=1)
        grid_area.rowconfigure(1, weight=1)

        stock_frame = ttk.LabelFrame(
            grid_area, text="Inventory by Blood Type", padding=8
        )
        stock_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))
        stock_cols = (
            ("blood_type", "Blood Type", 80),
            ("remaining_units", "Remaining", 82),
            ("consumed_units", "Consumed", 82),
            ("expired_units", "Expired", 78),
            ("total_units", "Total", 70),
        )
        self.stock_table, self.stock_tree = build_table(stock_frame, stock_cols, height=6)
        self.stock_table.pack(fill="both", expand=True)

        status_frame = ttk.LabelFrame(
            grid_area, text="Hospital Requests by Status", padding=8
        )
        status_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))
        status_cols = (
            ("status", "Status", 120),
            ("requests_count", "Requests", 105),
        )
        self.status_table, self.status_tree = build_table(
            status_frame, status_cols, height=6
        )
        self.status_table.pack(fill="both", expand=True)

        expiring_frame = ttk.LabelFrame(
            grid_area, text="Expiring-Soon Units", padding=8
        )
        expiring_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 6))

        exp_controls = ttk.Frame(expiring_frame)
        exp_controls.pack(fill="x", pady=(0, 6))
        ttk.Label(exp_controls, text="Within days:").pack(side="left")
        self.days_entry = ttk.Entry(exp_controls, textvariable=self.days_var, width=8)
        self.days_entry.pack(side="left", padx=6)
        self.days_entry.bind("<Return>", lambda _e: self.on_apply_days())
        ttk.Button(
            exp_controls, text="Apply", command=self.on_apply_days
        ).pack(side="left", padx=4)
        ttk.Label(
            exp_controls,
            textvariable=self.expiring_summary_var,
            foreground="#5b6472",
        ).pack(side="right")

        exp_cols = (
            ("unit_id", "Unit", 48),
            ("blood_type", "Type", 54),
            ("donor_name", "Donor", 100),
            ("donation_date", "Donation", 78),
            ("expiry_date", "Expiry", 78),
            ("days_remaining", "Days Left", 72),
        )
        self.expiring_table, self.expiring_tree = build_table(
            expiring_frame, exp_cols, height=6
        )
        self.expiring_table.pack(fill="both", expand=True)

        consumption_frame = ttk.LabelFrame(
            grid_area, text="Hospital Consumption by Request", padding=8
        )
        consumption_frame.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        consumption_cols = (
            ("hospital_name", "Hospital", 100),
            ("blood_type", "Type", 48),
            ("request_date", "Date", 76),
            ("requested_units", "Requested", 68),
            ("consumed_units", "Consumed", 62),
            ("remaining_units", "Remaining", 68),
            ("status", "Status", 72),
        )
        self.consumption_table, self.consumption_tree = build_table(
            consumption_frame, consumption_cols, height=6
        )
        self.consumption_table.pack(fill="both", expand=True)

    def _parse_positive_days(self):
        raw = self.days_var.get().strip()
        try:
            days = int(raw)
        except ValueError:
            days = 0
        if days <= 0:
            messagebox.showerror(
                "Invalid days",
                "Expiry days must be a positive integer (1 or greater).",
            )
            return None
        return days

    def on_apply_days(self):
        self.refresh()

    def _refresh_data(self):
        days = self._parse_positive_days()
        if days is None:
            return

        stock_rows = reports.report_valid_stock_by_blood_type()
        status_rows = reports.report_requests_by_status()
        expiring_rows = reports.report_expiring_soon(days=days)
        consumption_rows = reports.report_hospital_consumption()

        clear_tree(self.stock_tree)
        for idx, row in enumerate(stock_rows):
            self.stock_tree.insert(
                "",
                "end",
                values=(
                    row["blood_type"],
                    row["remaining_units"],
                    row["consumed_units"],
                    row["expired_units"],
                    row["total_units"],
                ),
                tags=row_tags_for(idx),
            )

        clear_tree(self.status_tree)
        for idx, row in enumerate(status_rows):
            st = row["status"]
            self.status_tree.insert(
                "",
                "end",
                values=(st, row["requests_count"]),
                tags=row_tags_for(idx, status=st),
            )

        clear_tree(self.expiring_tree)
        for idx, row in enumerate(expiring_rows):
            self.expiring_tree.insert(
                "",
                "end",
                values=(
                    row["unit_id"],
                    row["blood_type"],
                    row["donor_name"],
                    row["donation_date"],
                    row["expiry_date"],
                    row["days_remaining"],
                ),
                tags=row_tags_for(idx),
            )
        self.expiring_summary_var.set(
            f"{len(expiring_rows)} unit(s) expiring within {days} day(s)"
        )

        clear_tree(self.consumption_tree)
        for idx, row in enumerate(consumption_rows):
            self.consumption_tree.insert(
                "",
                "end",
                values=(
                    row["hospital_name"],
                    row["blood_type"],
                    row["request_date"],
                    row["requested_units"],
                    row["consumed_units"],
                    row["remaining_units"],
                    row["status"],
                ),
                tags=row_tags_for(idx, status=row["status"]),
            )

    def on_export_csv(self):
        choice = self.report_choice_var.get()
        spec = REPORT_SPECS.get(choice)
        if spec is None:
            messagebox.showerror("Error", "Please select a valid report to export.")
            return

        key = spec["key"]
        fieldnames = spec["fieldnames"]
        default_filename = spec["default_filename"]

        try:
            if key == "valid_stock":
                rows = reports.report_valid_stock_by_blood_type()
            elif key == "expiring_soon":
                days = self._parse_positive_days()
                if days is None:
                    return
                rows = reports.report_expiring_soon(days=days)
                default_filename = f"expiring_soon_{days}d.csv"
            elif key == "requests_by_status":
                rows = reports.report_requests_by_status()
            elif key == "hospital_consumption":
                rows = reports.report_hospital_consumption()
            elif key == "unfulfilled_requests":
                rows = reports.report_unfulfilled_requests()
            elif key == "low_stock":
                rows = reports.report_low_stock_alerts()
            else:
                return
        except Exception as e:
            report_error(e)
            return

        filepath = filedialog.asksaveasfilename(
            parent=self,
            title="Export Report to CSV",
            defaultextension=".csv",
            initialfile=default_filename,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not filepath:
            return

        try:
            count = reports.export_report_to_csv(rows, filepath, fieldnames=fieldnames)
        except Exception as e:
            report_error(e)
            return

        messagebox.showinfo(
            "Export Complete",
            f"Exported {count} row(s) to:\n{filepath}",
        )


class App(tk.Tk):

    def __init__(self, demo=False):
        super().__init__()
        self.demo = demo
        title = "LifeLink Blood Bank (Demo Mode)" if demo else "LifeLink Blood Bank"
        self.title(title)
        self.geometry("1020x740")
        self.minsize(900, 640)
        configure_styles(self)

        header = tk.Frame(self, bg="#8b1e24", padx=16, pady=10)
        header.pack(fill="x")
        tk.Label(
            header,
            text="LifeLink Blood Bank",
            font=("Segoe UI", 16, "bold"),
            bg="#8b1e24",
            fg="#ffffff",
        ).pack(side="left")
        subtitle = "Donor Registry, Inventory & FEFO Request Management"
        if demo:
            subtitle += "  [DEMO MODE]"
        tk.Label(
            header,
            text=subtitle,
            font=("Segoe UI", 9),
            bg="#8b1e24",
            fg="#fde8e8",
        ).pack(side="right", anchor="s", pady=(0, 2))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.donor = DonorTab(self.notebook, self.refresh_all)
        self.donation = DonationTab(self.notebook, self.refresh_all)
        self.stock = StockTab(self.notebook)
        self.requests = RequestTab(self.notebook, self.refresh_after_request)
        self.reports = ReportsTab(self.notebook)
        self.notebook.add(self.donor, text="Donors")
        self.notebook.add(self.donation, text="Record Donation")
        self.notebook.add(self.stock, text="Stock Board")
        self.notebook.add(self.requests, text="Hospital Requests")
        self.notebook.add(self.reports, text="Reports")
        self.refresh_all()

    def refresh_all(self):
        safe_refresh(
            self.donor._refresh_data,
            self.donation._refresh_data,
            self.stock._refresh_data,
            self.requests._refresh_data,
            self.reports._refresh_data,
        )

    def refresh_after_request(self):
        safe_refresh(
            self.stock._refresh_data,
            self.requests._refresh_data,
            self.reports._refresh_data,
        )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="LifeLink Blood Bank Manager")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Seed the database with demo sample records if empty.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        database.init_db(db_path=database.DB_PATH, with_seed=args.demo)
    except Exception as e:
        print("Cannot start: database initialisation failed.", file=sys.stderr)
        print("Details:", e, file=sys.stderr)
        sys.exit(1)
    App(demo=args.demo).mainloop()


if __name__ == "__main__":
    main()
