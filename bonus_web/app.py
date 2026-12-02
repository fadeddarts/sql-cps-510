"""Local web interface for the CPS510 hospital database.

Run from the project folder while the school VPN is connected:

    python3 -m pip install flask oracledb
    python3 bonus_web/app.py

The login is taken from DB_USER and DB_PASSWORD if those are set.
Otherwise it is read from CPS510_A9.py or Assignment9/CPS510_A9.py.
This program does not modify those files.

Open http://127.0.0.1:5050
"""

import importlib.util
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import oracledb
from flask import Flask, flash, redirect, render_template, request, url_for

from schema import (
    CREATE_STATEMENTS,
    DROP_ORDER,
    INSERT_STATEMENTS,
    REPORTS,
    TABLES,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DSN = "orsrv1.cs.torontomu.ca:1521/orcldb"
app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config["TEMPLATES_AUTO_RELOAD"] = True


@app.context_processor
def inject_tables():
    return {"tables": TABLES}


def load_login():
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


def connect():
    login = load_login()
    if login is None:
        raise RuntimeError(
            "No database login found. Set DB_USER and DB_PASSWORD, or put them in CPS510_A9.py."
        )
    user, password, dsn = login
    return oracledb.connect(user=user, password=password, dsn=dsn)


def db_error(exc):
    return getattr(exc, "message", None) or str(exc)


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
    if column["choices"] and text.upper() not in column["choices"]:
        raise ValueError(f"{column['name']} must be {' or '.join(column['choices'])}.")
    return text


def table_or_404(name):
    key = (name or "").upper()
    if key not in TABLES:
        return None
    return key


def fetch_dicts(cursor):
    columns = [item[0] for item in cursor.description]
    rows = []
    for record in cursor.fetchall():
        rows.append({column: value for column, value in zip(columns, record)})
    return columns, rows


def pk_from_request(table):
    values = {}
    for name in TABLES[table]["pk"]:
        column = next(item for item in TABLES[table]["columns"] if item["name"] == name)
        values[name] = parse_value(column, request.values.get(name))
    return values


def form_values(table, source):
    values = {}
    for column in TABLES[table]["columns"]:
        if column["insert"] or column["editable"]:
            values[column["name"]] = parse_value(column, source.get(column["name"]))
    return values


def where_clause(table, keys):
    parts = [f"{name.lower()} = :pk_{name.lower()}" for name in TABLES[table]["pk"]]
    binds = {f"pk_{name.lower()}": keys[name] for name in TABLES[table]["pk"]}
    return " AND ".join(parts), binds


def database_status():
    names = list(TABLES)
    try:
        with connect() as connection:
            cursor = connection.cursor()
            binds = {f"t{i}": name for i, name in enumerate(names)}
            placeholders = ", ".join(f":{key}" for key in binds)
            cursor.execute(
                f"SELECT table_name FROM user_tables WHERE table_name IN ({placeholders})",
                binds,
            )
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
        return {"ready": False, "missing": [], "error": db_error(exc)}


@app.route("/")
def home():
    return render_template("index.html", tables=TABLES, status=database_status(), title="Home")


@app.route("/setup", methods=["GET", "POST"])
def setup():
    if request.method == "POST":
        action = request.form.get("action")
        try:
            with connect() as connection:
                cursor = connection.cursor()
                if action == "drop":
                    if request.form.get("confirm") != "yes":
                        flash("Tick the confirmation box before dropping the tables.", "error")
                        return redirect(url_for("setup"))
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
                    flash("Dropped: " + (", ".join(dropped) or "nothing was present."), "ok")
                elif action == "create":
                    for statement in CREATE_STATEMENTS:
                        cursor.execute(statement)
                    flash("Created all 9 tables.", "ok")
                elif action == "populate":
                    for statement in INSERT_STATEMENTS:
                        cursor.execute(statement)
                    connection.commit()
                    flash("Loaded the sample hospital records.", "ok")
                else:
                    flash("Unknown setup action.", "error")
        except Exception as exc:
            flash(db_error(exc), "error")
        return redirect(url_for("setup"))
    return render_template("setup.html", drop_order=DROP_ORDER, title="Setup")


@app.route("/reports")
def reports():
    return render_template("reports.html", reports=REPORTS, title="Reports")


@app.route("/reports/<report_id>")
def report(report_id):
    chosen = next((item for item in REPORTS if item[0] == report_id), None)
    if chosen is None:
        flash("That report does not exist.", "error")
        return redirect(url_for("reports"))
    _, title, note, sql = chosen
    try:
        with connect() as connection:
            cursor = connection.cursor()
            cursor.execute(sql)
            columns, rows = fetch_dicts(cursor)
    except Exception as exc:
        flash(db_error(exc), "error")
        return redirect(url_for("reports"))
    return render_template(
        "report.html",
        title=title,
        note=note,
        columns=columns,
        rows=rows,
        display=display,
    )


@app.route("/search", methods=["GET", "POST"])
def search():
    rows = None
    columns = []
    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip().lower()
        last_name = request.form.get("last_name", "").strip().lower()
        try:
            with connect() as connection:
                cursor = connection.cursor()
                cursor.execute(
                    """
                    SELECT * FROM patient
                    WHERE LOWER(first_name) LIKE :fname
                      AND LOWER(last_name) LIKE :lname
                    ORDER BY patient_id
                    """,
                    {"fname": f"%{first_name}%", "lname": f"%{last_name}%"},
                )
                columns, rows = fetch_dicts(cursor)
        except Exception as exc:
            flash(db_error(exc), "error")
    return render_template(
        "search.html",
        title="Search patients",
        columns=columns,
        rows=rows,
        display=display,
    )


@app.route("/table/<name>")
def show_table(name):
    table = table_or_404(name)
    if table is None:
        flash("That table is not part of this application.", "error")
        return redirect(url_for("home"))
    try:
        with connect() as connection:
            cursor = connection.cursor()
            cursor.execute(f"SELECT * FROM {table}")
            columns, rows = fetch_dicts(cursor)
    except Exception as exc:
        flash(db_error(exc), "error")
        columns, rows = [], []
    return render_template(
        "table.html",
        table=table,
        meta=TABLES[table],
        columns=columns,
        rows=rows,
        display=display,
        title=TABLES[table]["label"],
    )


@app.route("/table/<name>/new", methods=["GET", "POST"])
def create_row(name):
    table = table_or_404(name)
    if table is None:
        flash("That table is not part of this application.", "error")
        return redirect(url_for("home"))
    meta = TABLES[table]
    if request.method == "POST":
        try:
            values = form_values(table, request.form)
            insert_columns = [column for column in meta["columns"] if column["insert"]]
            names = ", ".join(column["name"].lower() for column in insert_columns)
            binds = ", ".join(f":{column['name'].lower()}" for column in insert_columns)
            payload = {column["name"].lower(): values[column["name"]] for column in insert_columns}
            with connect() as connection:
                cursor = connection.cursor()
                cursor.execute(
                    f"INSERT INTO {table} ({names}) VALUES ({binds})",
                    payload,
                )
                connection.commit()
            flash(f"Added a {meta['label'].lower()} record.", "ok")
            return redirect(url_for("show_table", name=table))
        except Exception as exc:
            flash(db_error(exc), "error")
    fields = [column for column in meta["columns"] if column["insert"]]
    return render_template(
        "form.html",
        table=table,
        meta=meta,
        fields=fields,
        values={},
        mode="new",
        display=display,
        title=f"New {meta['label'].lower()}",
    )


@app.route("/table/<name>/edit", methods=["GET", "POST"])
def edit_row(name):
    table = table_or_404(name)
    if table is None:
        flash("That table is not part of this application.", "error")
        return redirect(url_for("home"))
    meta = TABLES[table]
    try:
        keys = pk_from_request(table)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("show_table", name=table))

    if request.method == "POST":
        try:
            values = form_values(table, request.form)
            editable = [
                column for column in meta["columns"]
                if column["editable"] and column["name"] not in meta["pk"]
            ]
            assignments = ", ".join(
                f"{column['name'].lower()} = :{column['name'].lower()}" for column in editable
            )
            clause, key_binds = where_clause(table, keys)
            payload = {column["name"].lower(): values[column["name"]] for column in editable}
            payload.update(key_binds)
            with connect() as connection:
                cursor = connection.cursor()
                cursor.execute(f"UPDATE {table} SET {assignments} WHERE {clause}", payload)
                if cursor.rowcount == 0:
                    connection.rollback()
                    flash("No matching record was updated.", "error")
                else:
                    connection.commit()
                    flash(f"Updated the {meta['label'].lower()} record.", "ok")
            return redirect(url_for("show_table", name=table))
        except Exception as exc:
            flash(db_error(exc), "error")

    clause, key_binds = where_clause(table, keys)
    try:
        with connect() as connection:
            cursor = connection.cursor()
            cursor.execute(f"SELECT * FROM {table} WHERE {clause}", key_binds)
            _, rows = fetch_dicts(cursor)
    except Exception as exc:
        flash(db_error(exc), "error")
        return redirect(url_for("show_table", name=table))
    if not rows:
        flash("That record was not found.", "error")
        return redirect(url_for("show_table", name=table))
    fields = [column for column in meta["columns"] if column["editable"] or column["name"] in meta["pk"]]
    return render_template(
        "form.html",
        table=table,
        meta=meta,
        fields=fields,
        values=rows[0],
        mode="edit",
        display=display,
        title=f"Edit {meta['label'].lower()}",
    )


@app.route("/table/<name>/delete", methods=["POST"])
def delete_row(name):
    table = table_or_404(name)
    if table is None:
        flash("That table is not part of this application.", "error")
        return redirect(url_for("home"))
    try:
        keys = pk_from_request(table)
        clause, key_binds = where_clause(table, keys)
        with connect() as connection:
            cursor = connection.cursor()
            cursor.execute(f"DELETE FROM {table} WHERE {clause}", key_binds)
            if cursor.rowcount == 0:
                connection.rollback()
                flash("No matching record was deleted.", "error")
            else:
                connection.commit()
                flash("Record deleted.", "ok")
    except Exception as exc:
        flash(db_error(exc), "error")
    return redirect(url_for("show_table", name=table))


@app.template_global()
def pk_query(table, row):
    parts = []
    for name in TABLES[table]["pk"]:
        parts.append(f"{name}={quote(display(row.get(name)))}")
    return "&".join(parts)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
