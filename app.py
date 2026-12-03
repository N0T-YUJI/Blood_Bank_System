import re
import sys
import traceback
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date
from models import ValidationError

try:
    import database
    import service
except ImportError as e:
    print("Cannot start: failed to import the database or service module.", file=sys.stderr)
    print("Details:", e, file=sys.stderr)
    sys.exit(1)

BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
STATUSES = ["AVAILABLE", "ISSUED", "EXPIRED"]
LOW_STOCK_LIMIT = 5


def report_error(e):
    traceback.print_exc()
    messagebox.showerror("Database error",
                         "The operation failed. Details were printed in the console.")


def safe_refresh(*refreshers):
    try:
        for refresh in refreshers:
            refresh()
    except Exception:
        traceback.print_exc()
        messagebox.showerror("Refresh failed",
                             "Could not load data from the database. "
                             "Details were printed in the console.")


def date_or_none(text):
    text = text.strip()
    return text or None


def clear_tree(tree):
    for item in tree.get_children():
        tree.delete(item)


def build_table(parent, columns, height=8):
    holder = ttk.Frame(parent)
    tree = ttk.Treeview(holder, columns=[c[0] for c in columns],
                        show="headings", height=height)
    for key, title, width in columns:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center")
    scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return holder, tree


class DonorTab(ttk.Frame):

    def __init__(self, parent, on_change):
        super().__init__(parent, padding=12)
        self.on_change = on_change
        self.name_var = tk.StringVar()
        self.age_var = tk.StringVar()
        self.weight_var = tk.StringVar()
        self.type_var = tk.StringVar()
        self.phone_var = tk.StringVar()
        self.last_var = tk.StringVar()

        form = ttk.LabelFrame(self, text="New Donor", padding=10)
        form.pack(fill="x")
        rows = [("Name", ttk.Entry(form, textvariable=self.name_var)),
                ("Age", ttk.Entry(form, textvariable=self.age_var)),
                ("Weight (kg)", ttk.Entry(form, textvariable=self.weight_var)),
                ("Blood Type", ttk.Combobox(form, textvariable=self.type_var,
                                            values=BLOOD_TYPES, state="readonly")),
                ("Phone", ttk.Entry(form, textvariable=self.phone_var)),
                ("Last Donation (YYYY-MM-DD, optional)",
                 ttk.Entry(form, textvariable=self.last_var))]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=4)
            widget.grid(row=i, column=1, sticky="ew", pady=4, padx=8)
        form.columnconfigure(1, weight=1)
        ttk.Button(form, text="Register Donor",
                   command=self.on_register).grid(row=len(rows), column=1,
                                                  sticky="e", pady=8)

        ttk.Label(self, text="Registered Donors").pack(anchor="w", pady=(12, 4))
        columns = (("id", "ID", 50), ("name", "Name", 170), ("age", "Age", 60),
                   ("weight", "Weight", 70), ("type", "Blood Type", 90),
                   ("phone", "Phone", 120), ("last", "Last Donation", 110))
        self.table, self.tree = build_table(self, columns)
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        clear_tree(self.tree)
        for d in service.list_donors():
            self.tree.insert("", "end", values=(d.donor_id, d.name, d.age,
                                                d.weight, d.blood_type,
                                                d.phone or "-",
                                                d.last_donation_date or "-"))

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
            service.register_donor(self.name_var.get(), age, weight,
                                   self.type_var.get(), self.phone_var.get(),
                                   date_or_none(self.last_var.get()))
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        messagebox.showinfo("Done", "Donor registered")
        for v in (self.name_var, self.age_var, self.weight_var,
                  self.type_var, self.phone_var, self.last_var):
            v.set("")
        self.on_change()


class DonationTab(ttk.Frame):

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
        ttk.Label(form, text="Donation Date (YYYY-MM-DD)").grid(row=1, column=0,
                                                                sticky="w", pady=4)
        ttk.Entry(form, textvariable=self.date_var).grid(row=1, column=1, sticky="ew",
                                                         padx=8, pady=4)
        ttk.Label(form, textvariable=self.info_var).grid(row=2, column=0, columnspan=2,
                                                         sticky="w", pady=6)
        ttk.Button(form, text="Record Donation",
                   command=self.on_donate).grid(row=3, column=1, sticky="e")
        form.columnconfigure(1, weight=1)

        ttk.Label(self, text="Pick a donor from the list").pack(anchor="w", pady=(12, 4))
        self.listbox = tk.Listbox(self, height=9, exportselection=False)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

    def on_search(self, event=None):
        word = self.search_var.get().strip().lower()
        if word != self.last_search:
            safe_refresh(self.refresh)

    def refresh(self):
        word = self.search_var.get().strip().lower()
        self.last_search = word
        self.donors = [d for d in service.list_donors()
                       if not word or word in d.name.lower() or word in (d.phone or "")]
        self.listbox.delete(0, "end")
        for d in self.donors:
            self.listbox.insert("end", f"{d.donor_id} - {d.name} - {d.blood_type}")
        self.info_var.set("No donor selected")

    def on_select(self, event=None):
        picked = self.listbox.curselection()
        if not picked:
            return
        d = self.donors[picked[0]]
        self.info_var.set(f"Donor: {d.name} - Blood Type: {d.blood_type} - "
                          f"Last Donation: {d.last_donation_date or 'none'}")

    def on_donate(self):
        picked = self.listbox.curselection()
        if not picked:
            messagebox.showerror("Error", "Choose a donor from the list")
            return
        donor = self.donors[picked[0]]
        try:
            unit = service.record_donation(donor.donor_id,
                                           date_or_none(self.date_var.get()))
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        messagebox.showinfo("Done", f"Donation recorded. New unit {unit.blood_type} "
                                    f"expires {unit.expiry_date}")
        self.on_change()


class StockTab(ttk.Frame):

    def __init__(self, parent):
        super().__init__(parent, padding=12)
        self.filter_type = tk.StringVar()
        self.filter_status = tk.StringVar()
        self.alert_var = tk.StringVar()

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Blood Type").pack(side="left")
        type_box = ttk.Combobox(top, textvariable=self.filter_type, state="readonly",
                                values=[""] + BLOOD_TYPES, width=6)
        type_box.pack(side="left", padx=6)
        ttk.Label(top, text="Status").pack(side="left")
        status_box = ttk.Combobox(top, textvariable=self.filter_status, state="readonly",
                                  values=[""] + STATUSES, width=12)
        status_box.pack(side="left", padx=6)
        for box in (type_box, status_box):
            box.bind("<<ComboboxSelected>>", lambda e: safe_refresh(self.refresh))

        self.counts = ttk.Frame(self)
        self.counts.pack(fill="x", pady=8)
        self.count_labels = {}
        for blood_type in BLOOD_TYPES:
            label = ttk.Label(self.counts, text=f"{blood_type}: 0")
            label.pack(side="left", padx=6)
            self.count_labels[blood_type] = label

        self.alert = ttk.Label(self, textvariable=self.alert_var, wraplength=820)
        self.alert.pack(anchor="w", pady=8)

        columns = (("unit", "Unit ID", 70), ("type", "Blood Type", 90),
                   ("collected", "Collected", 110),
                   ("expiry", "Expiry Date", 110), ("status", "Status", 100),
                   ("request", "Request ID", 90))
        self.table, self.tree = build_table(self, columns, height=10)
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        clear_tree(self.tree)
        blood_type = self.filter_type.get() or None
        status = self.filter_status.get() or None
        for u in service.list_units(blood_type=blood_type, status=status):
            self.tree.insert("", "end", values=(u.unit_id, u.blood_type,
                                                u.collection_date, u.expiry_date,
                                                u.status,
                                                u.request_id if u.request_id else "-"))
        counts = {blood_type: 0 for blood_type in BLOOD_TYPES}
        for unit in service.list_units(status="AVAILABLE"):
            counts[unit.blood_type] = counts.get(unit.blood_type, 0) + 1
        for blood_type, label in self.count_labels.items():
            count = counts.get(blood_type, 0)
            label.config(text=f"{blood_type}: {count}",
                         foreground="#b3261e" if count < LOW_STOCK_LIMIT else "#1b5e20")
        alerts = service.get_low_stock_alerts(LOW_STOCK_LIMIT)
        if alerts:
            text = f"Low stock alert: less than {LOW_STOCK_LIMIT} available units in " + \
                   " - ".join(f"{a['blood_type']} ({a['available_units']})" for a in alerts)
            self.alert_var.set(text)
            self.alert.config(foreground="#b3261e")
        else:
            self.alert_var.set(f"All blood types have {LOW_STOCK_LIMIT} or more available units")
            self.alert.config(foreground="#1b5e20")


class RequestTab(ttk.Frame):

    def __init__(self, parent, on_change):
        super().__init__(parent, padding=12)
        self.on_change = on_change
        self.hospital_var = tk.StringVar()
        self.type_var = tk.StringVar()
        self.units_var = tk.StringVar()
        self.date_var = tk.StringVar(value=str(date.today()))

        form = ttk.LabelFrame(self, text="New Hospital Request", padding=10)
        form.pack(fill="x")
        rows = [("Hospital Name", ttk.Entry(form, textvariable=self.hospital_var)),
                ("Blood Type", ttk.Combobox(form, textvariable=self.type_var,
                                            values=BLOOD_TYPES, state="readonly")),
                ("Units Needed", ttk.Entry(form, textvariable=self.units_var)),
                ("Request Date (YYYY-MM-DD)", ttk.Entry(form, textvariable=self.date_var))]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=4)
            widget.grid(row=i, column=1, sticky="ew", pady=4, padx=8)
        form.columnconfigure(1, weight=1)
        ttk.Button(form, text="Process Request",
                   command=self.on_create).grid(row=len(rows), column=1, sticky="e", pady=8)

        columns = (("id", "ID", 50), ("hospital", "Hospital", 170),
                   ("type", "Blood Type", 90), ("needed", "Needed", 80),
                   ("fulfilled", "Fulfilled", 80), ("status", "Status", 110),
                   ("date", "Request Date", 110))
        self.table, self.tree = build_table(self, columns, height=9)
        self.table.pack(fill="both", expand=True, pady=(12, 0))

    def refresh(self):
        clear_tree(self.tree)
        for r in service.list_requests():
            self.tree.insert("", "end", values=(r.request_id, r.hospital_name,
                                                r.blood_type, r.units_needed,
                                                r.units_fulfilled, r.status,
                                                r.request_date))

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
                messagebox.showerror("Error", "Request date must be in YYYY-MM-DD format, for example 2026-12-03")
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
            request = service.create_and_fulfill_request(self.hospital_var.get(),
                                                         self.type_var.get(),
                                                         needed, day)
        except ValidationError as e:
            messagebox.showerror("Rejected", str(e))
            return
        except Exception as e:
            report_error(e)
            return
        text = (f"Request {request.status}: {request.units_fulfilled} of "
                f"{request.units_needed} units issued")
        try:
            low = [a for a in service.get_low_stock_alerts(LOW_STOCK_LIMIT)
                   if a["blood_type"] == request.blood_type]
        except Exception:
            traceback.print_exc()
            low = []
        if low:
            text += (f"\n\nLow stock: only {low[0]['available_units']} "
                     f"{request.blood_type} unit(s) left.")
        if request.status == "FULFILLED" and not low:
            messagebox.showinfo("Request fulfilled", text)
        elif request.status == "FULFILLED":
            messagebox.showwarning("Fulfilled - low stock", text)
        else:
            messagebox.showwarning("Not fully issued", text)
        self.hospital_var.set("")
        self.units_var.set("")
        self.on_change()


class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("LifeLink Blood Bank (database)")
        self.geometry("900x640")
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        self.donor = DonorTab(notebook, self.refresh_all)
        self.donation = DonationTab(notebook, self.refresh_all)
        self.stock = StockTab(notebook)
        self.requests = RequestTab(notebook, self.refresh_after_request)
        notebook.add(self.donor, text="Donors")
        notebook.add(self.donation, text="Record Donation")
        notebook.add(self.stock, text="Stock Board")
        notebook.add(self.requests, text="Hospital Requests")
        self.refresh_all()

    def refresh_all(self):
        safe_refresh(self.donor.refresh, self.donation.refresh,
                     self.stock.refresh, self.requests.refresh)

    def refresh_after_request(self):
        safe_refresh(self.stock.refresh, self.requests.refresh)


if __name__ == "__main__":
    try:
        database.init_db(with_seed=False)
    except Exception as e:
        print("Cannot start: database initialisation failed.", file=sys.stderr)
        print("Details:", e, file=sys.stderr)
        sys.exit(1)
    App().mainloop()

