"""Tkinter interface for the CPS510 hospital database.

Live Oracle (school VPN required):

    python3 bonus_web/app.py

The window is the bonus GUI: drop, create, populate, query, search, update, delete, and exit.
Login comes from DB_USER and DB_PASSWORD, or from CPS510_A9.py.
"""

import importlib.util
import os
import socket
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import oracledb

from schema import CREATE_STATEMENTS, DROP_ORDER, INSERT_STATEMENTS, REPORTS, TABLES

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DSN = "orsrv1.cs.torontomu.ca:1521/orcldb"
BG = "#f5f5f7"
SURFACE = "#ffffff"
TEXT = "#1d1d1f"
MUTED = "#6e6e73"
ACCENT = "#0071e3"
DANGER = "#ff3b30"
def load_login():
    """Read DB_USER, DB_PASSWORD, and DB_DSN. Fall back to CPS510_A9.py. Never store the password in this file."""
    user = os.environ.get("DB_USER", "").strip()
    password = os.environ.get("DB_PASSWORD", "")
    dsn = os.environ.get("DB_DSN", DEFAULT_DSN).strip() or DEFAULT_DSN
    if user and password and user != "your_username":
        return user, password, dsn
    for path in (ROOT / "CPS510_A9.py", ROOT / "Assignment9" / "CPS510_A9.py"):
        if not path.exists():
            continue
        spec = importlib.util.spec_from_file_location("cps510_existing_login", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        found_user = str(getattr(module, "DB_USER", "")).strip()
        found_password = str(getattr(module, "DB_PASSWORD", ""))
        if found_user and found_password and found_user != "your_username":
            return found_user, found_password, getattr(module, "DB_DSN", dsn)
    return None


def open_cursor():
    """Open a connection the way the course handout does.

    python-oracledb uses thin mode, so this does not need a JDBC jar or an Oracle client.
    The username and password stay out of this file.
    """
    login = load_login()
    if login is None:
        raise RuntimeError("No database login found. Set DB_USER and DB_PASSWORD, or put them in CPS510_A9.py.")
    user, password, dsn = login
    result = {}

    def attempt():
        try:
            connection = oracledb.connect(
                user=user,
                password=password,
                dsn=dsn,
                tcp_connect_timeout=5,
            )
            result["connection"] = connection
            result["cursor"] = connection.cursor()
        except Exception as exc:
            result["error"] = exc

    worker = threading.Thread(target=attempt, daemon=True)
    worker.start()
    worker.join(6)
    if worker.is_alive():
        raise TimeoutError("timed out")
    if "error" in result:
        raise result["error"]
    return result["connection"], result["cursor"]


def close_cursor(connection, cursor):
    if cursor is not None:
        cursor.close()
    if connection is not None:
        connection.close()


def explain(exc):
    text = getattr(exc, "message", None) or str(exc)
    lowered = text.lower()
    if isinstance(exc, socket.gaierror) or any(marker in lowered for marker in ("nodename nor servname", "errno 8", "dpy-6005", "timed out", "network is unreachable", "connection refused", "no route to host")):
        return "Cannot reach the school database. Connect to the TMU VPN, then try again."
    return text


def display(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def parse_value(column, raw):
    text = (raw or "").strip()
    if text == "":
        if column["required"]:
            raise ValueError(f"{column['name']} is required.")
        return None
    kind = column["kind"]
    if kind == "int":
        try:
            return int(text)
        except ValueError as exc:
            raise ValueError(f"{column['name']} must be a whole number.") from exc
    if kind == "date":
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        raise ValueError(f"{column['name']} must look like 2026-10-05 07:00:00.")
    if column["choices"]:
        if text.upper() not in column["choices"]:
            raise ValueError(f"{column['name']} must be {' or '.join(column['choices'])}.")
        return text.upper()
    return text


def fetch_dicts(cursor):
    columns = [item[0] for item in cursor.description]
    rows = [{column: value for column, value in zip(columns, record)} for record in cursor.fetchall()]
    return columns, rows


def where_clause(table, keys):
    parts = [f"{name.lower()} = :pk_{name.lower()}" for name in TABLES[table]["pk"]]
    binds = {f"pk_{name.lower()}": keys[name] for name in TABLES[table]["pk"]}
    return " AND ".join(parts), binds


def database_status():
    """True only when all 9 tables exist and at least one has rows."""
    names = list(TABLES)
    connection = cursor = None
    try:
        connection, cursor = open_cursor()
        binds = {f"t{index}": name for index, name in enumerate(names)}
        placeholders = ", ".join(f":{key}" for key in binds)
        cursor.execute(f"SELECT table_name FROM user_tables WHERE table_name IN ({placeholders})", binds)
        present = {row[0] for row in cursor}
        missing = [name for name in names if name not in present]
        populated = False
        if not missing:
            for name in names:
                cursor.execute(f"SELECT COUNT(*) FROM {name}")
                if cursor.fetchone()[0]:
                    populated = True
                    break
        return {"ready": not missing and populated, "missing": missing, "error": None}
    except Exception as exc:
        return {"ready": False, "missing": [], "error": explain(exc)}
    finally:
        close_cursor(connection, cursor)


def query(sql, binds=None):
    """Run a SELECT and return column names plus row dictionaries."""
    connection, cursor = open_cursor()
    try:
        cursor.execute(sql, binds or {})
        return fetch_dicts(cursor)
    finally:
        close_cursor(connection, cursor)


class HospitalApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Hospital records")
        self.geometry("1080x700")
        self.minsize(860, 560)
        self.configure(background=BG)
        self._style()
        self._chrome()
        self._home_check = 0
        self._home_results = {}
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))
        self.after(50, self.show_home)

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=("Helvetica", 13))
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=SURFACE)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Card.TLabel", background=SURFACE, foreground=TEXT)
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Helvetica", 28, "bold"))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED)
        style.configure("CardMuted.TLabel", background=SURFACE, foreground=MUTED)
        style.configure("TButton", padding=(14, 8), font=("Helvetica", 13))
        style.configure("Accent.TButton", padding=(14, 8), background=ACCENT, foreground="#ffffff", font=("Helvetica", 13, "bold"))
        style.map("Accent.TButton", background=[("active", "#0077ed"), ("pressed", "#0066cc")])
        style.configure("Danger.TButton", padding=(14, 8), foreground=DANGER)
        style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, rowheight=28, font=("Helvetica", 12))
        style.configure("Treeview.Heading", font=("Helvetica", 11, "bold"), foreground=MUTED)
        style.configure("TEntry", padding=6)
        style.configure("TCombobox", padding=6)

    def _chrome(self):
        bar = ttk.Frame(self, padding=(20, 12))
        bar.pack(fill="x")
        ttk.Label(bar, text="Hospital records", font=("Helvetica", 16, "bold")).pack(side="left")
        nav = ttk.Frame(bar)
        nav.pack(side="right")
        for label, command in (("Home", self.show_home), ("Search", self.show_search), ("Reports", self.show_reports), ("Setup", self.show_setup), ("Exit", self.destroy)):
            ttk.Button(nav, text=label, command=command).pack(side="left", padx=4)
        self.body = ttk.Frame(self, padding=(24, 8, 24, 16))
        self.body.pack(fill="both", expand=True)
        self.status_label = ttk.Label(self, text="", style="Muted.TLabel", padding=(24, 8))
        self.status_label.pack(fill="x")

    def clear(self):
        for child in self.body.winfo_children():
            child.destroy()

    def status(self, text):
        self.status_label.configure(text=text)

    def show_home(self):
        self.clear()
        self._home_check += 1
        token = self._home_check
        self.status("Checking the database...")
        ttk.Label(self.body, text="Home", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body, text="Checking the database...", style="Muted.TLabel").pack(anchor="w", pady=(12, 0))
        self.lift()
        self.update_idletasks()
        threading.Thread(target=self._finish_home, args=(token,), daemon=True).start()
        self.after(200, lambda: self._poll_home(token))

    def _finish_home(self, token):
        self._home_results[token] = database_status()

    def _poll_home(self, token):
        if token != self._home_check:
            return
        status = self._home_results.pop(token, None)
        if status is None:
            self.after(200, lambda: self._poll_home(token))
            return
        self._render_home(token, status)

    def _render_home(self, token, status):
        if token != self._home_check:
            return
        self.clear()
        ttk.Label(self.body, text="Home", style="Title.TLabel").pack(anchor="w")
        if not status["ready"]:
            card = ttk.Frame(self.body, style="Card.TFrame", padding=20)
            card.pack(fill="x", pady=(20, 0))
            ttk.Label(card, text="Set up the database first", style="Card.TLabel", font=("Helvetica", 16, "bold")).pack(anchor="w")
            if status["error"]:
                note = status["error"]
            elif status["missing"]:
                note = "The hospital tables are not in this account yet. Create them, then load the sample rows."
            else:
                note = "The tables exist, but they have no rows. Load the sample records before opening a table."
            ttk.Label(card, text=note, style="CardMuted.TLabel", wraplength=720).pack(anchor="w", pady=(6, 12))
            ttk.Button(card, text="Open setup", style="Accent.TButton", command=self.show_setup).pack(anchor="w")
            self.status("Tables stay closed until the database is ready.")
            return
        self.status("Connected.")
        ttk.Label(self.body, text="Open a table", style="Muted.TLabel").pack(anchor="w", pady=(22, 6))
        grid = ttk.Frame(self.body)
        grid.pack(anchor="w", fill="x")
        for index, name in enumerate(TABLES):
            ttk.Button(
                grid,
                text=TABLES[name]["label"],
                command=lambda table=name: self.show_table(table),
            ).grid(row=index // 3, column=index % 3, padx=4, pady=4, sticky="ew")
        for column in range(3):
            grid.columnconfigure(column, weight=1)
        actions = ttk.Frame(self.body)
        actions.pack(anchor="w", pady=(28, 0))
        ttk.Label(actions, text="Daily lookups", font=("Helvetica", 16, "bold")).pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(actions)
        row.pack(anchor="w")
        ttk.Button(row, text="Search patients", style="Accent.TButton", command=self.show_search).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Reports", command=self.show_reports).pack(side="left")
        card = ttk.Frame(self.body, style="Card.TFrame", padding=20)
        card.pack(fill="x", pady=(28, 0))
        ttk.Label(card, text="Database setup", style="Card.TLabel", font=("Helvetica", 15, "bold")).pack(anchor="w")
        ttk.Label(card, text="Create tables, load sample rows, or remove them. These change the account.", style="CardMuted.TLabel").pack(anchor="w", pady=(4, 12))
        ttk.Button(card, text="Open setup", command=self.show_setup).pack(anchor="w")

    def show_setup(self):
        self._home_check += 1
        self.clear()
        self.status("")
        ttk.Label(self.body, text="Setup", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body, text="Create builds the empty tables. Sample rows load only when those tables are empty and their ids start at 1.", style="Muted.TLabel", wraplength=760).pack(anchor="w", pady=(8, 16))
        buttons = ttk.Frame(self.body)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Create tables", style="Accent.TButton", command=self.create_tables).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Load sample records", command=self.populate_tables).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Drop tables", style="Danger.TButton", command=self.drop_tables).pack(side="left")
        ttk.Label(self.body, text="Drop removes the hospital tables, children first: " + ", ".join(name.lower() for name in DROP_ORDER) + ".", style="Muted.TLabel", wraplength=760).pack(anchor="w", pady=(16, 0))

    def drop_tables(self):
        if not messagebox.askyesno("Drop tables", "This deletes the hospital tables in this account. Continue?", parent=self):
            return
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            dropped = []
            for table in DROP_ORDER:
                try:
                    cursor.execute(f"DROP TABLE {table} CASCADE CONSTRAINTS")
                    dropped.append(table.lower())
                except oracledb.DatabaseError as exc:
                    code = getattr(getattr(exc, "args", [None])[0], "code", None)
                    if code != 942:
                        raise
            connection.commit()
            self.status("Dropped: " + (", ".join(dropped) or "nothing was present."))
        except Exception as exc:
            messagebox.showerror("Drop tables", explain(exc), parent=self)
        finally:
            close_cursor(connection, cursor)

    def create_tables(self):
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            for statement in CREATE_STATEMENTS:
                cursor.execute(statement)
            self.status("Created all 9 tables.")
        except Exception as exc:
            messagebox.showerror("Create tables", explain(exc), parent=self)
        finally:
            close_cursor(connection, cursor)

    def populate_tables(self):
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            for statement in INSERT_STATEMENTS:
                cursor.execute(statement)
            connection.commit()
            self.status("Loaded the sample hospital records.")
        except Exception as exc:
            messagebox.showerror("Load sample records", explain(exc), parent=self)
        finally:
            close_cursor(connection, cursor)

    def show_search(self):
        self._home_check += 1
        self.clear()
        self.status("")
        ttk.Label(self.body, text="Search patients", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body, text="Match a first name, a last name, or both. Leave a box blank to ignore that part of the name.", style="Muted.TLabel").pack(anchor="w", pady=(8, 12))
        form = ttk.Frame(self.body)
        form.pack(anchor="w", fill="x")
        first = tk.StringVar()
        last = tk.StringVar()
        ttk.Label(form, text="First name").grid(row=0, column=0, sticky="w")
        ttk.Label(form, text="Last name").grid(row=0, column=1, sticky="w", padx=(12, 0))
        first_entry = ttk.Entry(form, textvariable=first, width=28)
        last_entry = ttk.Entry(form, textvariable=last, width=28)
        first_entry.grid(row=1, column=0, sticky="w", pady=(4, 0))
        last_entry.grid(row=1, column=1, sticky="w", padx=(12, 0), pady=(4, 0))
        tree_wrap, tree = self._tree(self.body)
        tree_wrap.pack(fill="both", expand=True, pady=(16, 0))

        def run_search(_event=None):
            try:
                columns, rows = query(
                    "SELECT * FROM patient WHERE LOWER(first_name) LIKE :fname AND LOWER(last_name) LIKE :lname ORDER BY patient_id",
                    {"fname": f"%{first.get().strip().lower()}%", "lname": f"%{last.get().strip().lower()}%"},
                )
            except Exception as exc:
                messagebox.showerror("Search patients", explain(exc), parent=self)
                return
            self._fill_tree(tree, columns, rows)
            word = "match" if len(rows) == 1 else "matches"
            self.status(f"{len(rows)} {word}.")

        ttk.Button(form, text="Search", style="Accent.TButton", command=run_search).grid(row=1, column=2, padx=(12, 0), pady=(4, 0))
        first_entry.bind("<Return>", run_search)
        last_entry.bind("<Return>", run_search)
        first_entry.focus_set()

    def show_reports(self):
        self._home_check += 1
        self.clear()
        self.status("")
        ttk.Label(self.body, text="Reports", style="Title.TLabel").pack(anchor="w")
        # Advanced queries: doctors who also have a shift, patients still admitted (join), and medication stock grouped by prescription requirement.
        ttk.Label(self.body, text="Shifts, current admissions, and medication stock.", style="Muted.TLabel").pack(anchor="w", pady=(8, 12))
        buttons = ttk.Frame(self.body)
        buttons.pack(anchor="w", fill="x")
        note = ttk.Label(self.body, text="Choose a report.", style="Muted.TLabel", wraplength=760)
        note.pack(anchor="w", pady=(12, 0))
        tree_wrap, tree = self._tree(self.body)
        tree_wrap.pack(fill="both", expand=True, pady=(8, 0))

        def open_report(item):
            _report_id, title, description, sql = item
            try:
                columns, rows = query(sql)
            except Exception as exc:
                messagebox.showerror(title, explain(exc), parent=self)
                return
            note.configure(text=description)
            self._fill_tree(tree, columns, rows)
            self.status(f"{title}: {len(rows)} rows.")

        for item in REPORTS:
            ttk.Button(buttons, text=item[1], command=lambda chosen=item: open_report(chosen)).pack(anchor="w", pady=(0, 6))

    def show_table(self, name):
        self._home_check += 1
        status = database_status()
        if not status["ready"]:
            messagebox.showinfo("Set up the database first", status["error"] or "Create the tables and load the sample rows before opening a table.", parent=self)
            self.show_home()
            return
        meta = TABLES[name]
        self.clear()
        header = ttk.Frame(self.body)
        header.pack(fill="x")
        ttk.Label(header, text=meta["label"], style="Title.TLabel").pack(side="left")
        ttk.Button(header, text="Add record", style="Accent.TButton", command=lambda: self.add_record(name)).pack(side="right")
        key_note = " and ".join(column.lower() for column in meta["pk"])
        ttk.Label(self.body, text=f"Update and delete use the primary key: {key_note}.", style="Muted.TLabel").pack(anchor="w", pady=(6, 8))
        tree_wrap, tree = self._tree(self.body)
        tree_wrap.pack(fill="both", expand=True)
        actions = ttk.Frame(self.body)
        actions.pack(anchor="w", pady=(10, 0))
        ttk.Button(actions, text="Update", command=lambda: self.edit_record(name, tree)).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Delete", style="Danger.TButton", command=lambda: self.delete_record(name, tree)).pack(side="left")
        tree.bind("<Double-1>", lambda _event: self.edit_record(name, tree))
        self.reload_table(name, tree)

    def reload_table(self, name, tree):
        try:
            columns, rows = query(f"SELECT * FROM {name}")
        except Exception as exc:
            messagebox.showerror(TABLES[name]["label"], explain(exc), parent=self)
            self._fill_tree(tree, [], [])
            return
        self._fill_tree(tree, columns, rows)
        word = "record" if len(rows) == 1 else "records"
        self.status(f"{len(rows)} {word}.")

    def add_record(self, name):
        meta = TABLES[name]
        fields = [column for column in meta["columns"] if column["insert"]]
        values = self.record_form(f"New {meta['label'].lower()}", fields, {})
        if values is None:
            return
        names = ", ".join(column["name"].lower() for column in fields)
        binds = ", ".join(f":{column['name'].lower()}" for column in fields)
        payload = {column["name"].lower(): values[column["name"]] for column in fields}
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            cursor.execute(f"INSERT INTO {name} ({names}) VALUES ({binds})", payload)
            connection.commit()
        except Exception as exc:
            messagebox.showerror("Add record", explain(exc), parent=self)
            return
        finally:
            close_cursor(connection, cursor)
        self.status(f"Added a {meta['label'].lower()} record.")
        self.show_table(name)

    def edit_record(self, name, tree):
        row = self.selected_row(tree)
        if row is None:
            messagebox.showinfo("Update", "Select a record first.", parent=self)
            return
        meta = TABLES[name]
        fields = [column for column in meta["columns"] if column["editable"] or column["name"] in meta["pk"]]
        values = self.record_form(f"Edit {meta['label'].lower()}", fields, row, locked=set(meta["pk"]))
        if values is None:
            return
        editable = [column for column in fields if column["name"] not in meta["pk"] and column["editable"]]
        assignments = ", ".join(f"{column['name'].lower()} = :{column['name'].lower()}" for column in editable)
        clause, key_binds = where_clause(name, {column: row[column] for column in meta["pk"]})
        payload = {column["name"].lower(): values[column["name"]] for column in editable}
        payload.update(key_binds)
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            cursor.execute(f"UPDATE {name} SET {assignments} WHERE {clause}", payload)
            if cursor.rowcount == 0:
                connection.rollback()
                messagebox.showerror("Update", "No matching record was updated.", parent=self)
                return
            connection.commit()
        except Exception as exc:
            messagebox.showerror("Update", explain(exc), parent=self)
            return
        finally:
            close_cursor(connection, cursor)
        self.status(f"Updated the {meta['label'].lower()} record.")
        self.show_table(name)

    def delete_record(self, name, tree):
        row = self.selected_row(tree)
        if row is None:
            messagebox.showinfo("Delete", "Select a record first.", parent=self)
            return
        if not messagebox.askyesno("Delete", "Delete this record?", parent=self):
            return
        meta = TABLES[name]
        clause, key_binds = where_clause(name, {column: row[column] for column in meta["pk"]})
        connection = cursor = None
        try:
            connection, cursor = open_cursor()
            cursor.execute(f"DELETE FROM {name} WHERE {clause}", key_binds)
            if cursor.rowcount == 0:
                connection.rollback()
                messagebox.showerror("Delete", "No matching record was deleted.", parent=self)
                return
            connection.commit()
        except Exception as exc:
            messagebox.showerror("Delete", explain(exc), parent=self)
            return
        finally:
            close_cursor(connection, cursor)
        self.status("Record deleted.")
        self.show_table(name)

    def selected_row(self, tree):
        selected = tree.selection()
        if not selected:
            return None
        return tree.rows[int(selected[0])]

    def record_form(self, title, fields, values, locked=()):
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(background=BG)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=title, font=("Helvetica", 18, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        variables = {}
        for index, field in enumerate(fields, start=1):
            label = field["name"].lower().replace("_", " ")
            if field["kind"] == "date":
                label += "  (2026-10-05 07:00:00)"
            ttk.Label(frame, text=label).grid(row=index, column=0, sticky="w", pady=4, padx=(0, 12))
            variable = tk.StringVar(value=display(values.get(field["name"])))
            variables[field["name"]] = variable
            if field["choices"]:
                widget = ttk.Combobox(frame, textvariable=variable, state="readonly", width=36, values=list(field["choices"]))
            else:
                widget = ttk.Entry(frame, textvariable=variable, width=38)
                if field["name"] in locked or not field["editable"]:
                    widget.configure(state="readonly")
            widget.grid(row=index, column=1, sticky="ew", pady=4)
        result = {}

        def save():
            try:
                result["values"] = {field["name"]: parse_value(field, variables[field["name"]].get()) for field in fields if field["name"] not in locked}
            except ValueError as exc:
                messagebox.showerror("Check the form", str(exc), parent=dialog)
                return
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=save).pack(side="right", padx=(0, 8))
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.bind("<Return>", lambda _event: save())
        dialog.update_idletasks()
        dialog.geometry(f"+{self.winfo_rootx() + 80}+{self.winfo_rooty() + 60}")
        self.wait_window(dialog)
        return result.get("values")

    def _tree(self, parent):
        wrap = ttk.Frame(parent)
        tree = ttk.Treeview(wrap, show="headings")
        y_scroll = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        x_scroll = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        tree.rows = []
        return wrap, tree

    def _fill_tree(self, tree, columns, rows):
        tree.delete(*tree.get_children())
        tree.rows = rows
        tree.configure(columns=columns)
        for column in columns:
            tree.heading(column, text=column.lower())
            tree.column(column, width=140, minwidth=80, anchor="w", stretch=True)
        for index, row in enumerate(rows):
            tree.insert("", "end", iid=str(index), values=[display(row.get(column)) for column in columns])


if __name__ == "__main__":
    HospitalApp().mainloop()
