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
from jinja2 import DictLoader

from schema import (
    CREATE_STATEMENTS,
    DROP_ORDER,
    INSERT_STATEMENTS,
    REPORTS,
    TABLES,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DSN = "orsrv1.cs.torontomu.ca:1521/orcldb"
PAGES = {
    'base.html': '''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ title }} · Hospital records</title>
  <style>
:root {
  --bg: #f5f5f7;
  --surface: #fff;
  --surface-hover: #fafafc;
  --header: rgba(251, 251, 253, 0.8);
  --field: #f5f5f7;
  --border: #d2d2d7;
  --text: #1d1d1f;
  --muted: #6e6e73;
  --accent: #0071e3;
  --accent-hover: #0077ed;
  --accent-text: #fff;
  --focus: rgba(0, 113, 227, 0.18);
  --danger: #ff3b30;
  --shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
  --chevron: rgba(0, 0, 0, 0.35);
  --caret: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8' fill='none'%3E%3Cpath d='M1 1.5L6 6.5L11 1.5' stroke='%236e6e73' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  --control-h: 40px;
  --control-radius: 10px;
  color-scheme: light;
}

html[data-theme="night"] {
  --bg: #0c0d10;
  --surface: #16181d;
  --surface-hover: #1d2027;
  --header: rgba(12, 13, 16, 0.82);
  --field: #12141a;
  --border: rgba(255, 255, 255, 0.08);
  --text: #f2f3f5;
  --muted: #9aa0ab;
  --accent: #e7e9ee;
  --accent-hover: #f5f6f8;
  --accent-text: #0c0d10;
  --focus: rgba(255, 255, 255, 0.16);
  --chevron: rgba(255, 255, 255, 0.45);
  --caret: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8' fill='none'%3E%3Cpath d='M1 1.5L6 6.5L11 1.5' stroke='%239aa0ab' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  --danger: #e07a76;
  --shadow: none;
  color-scheme: dark;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-weight: 400;
  line-height: 1.47;
  letter-spacing: -0.01em;
  -webkit-font-smoothing: antialiased;
}

header {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 24px;
  min-height: 52px;
  padding: 8px 28px;
  background: var(--header);
  border-bottom: 1px solid var(--border);
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
}

.brand {
  color: var(--text);
  font-size: 17px;
  font-weight: 600;
  letter-spacing: -0.022em;
  text-decoration: none;
}

nav {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px;
}

nav a {
  color: var(--text);
  text-decoration: none;
  font-size: 13px;
  font-weight: 400;
  padding: 6px 12px;
  border-radius: 980px;
}

nav a:hover { color: var(--accent); background: transparent; }

nav a.active {
  color: var(--accent);
  background: transparent;
}

html[data-theme="night"] nav a.active {
  color: var(--text);
  background: var(--surface-hover);
}

.table-pick { max-width: 320px; margin: 0; }
.table-pick select { width: 100%; }

main {
  max-width: 1060px;
  margin: 0 auto;
  padding: 48px 28px 96px;
}

h1, h2, p, a, button, input, select, label, th, td { font-family: inherit; }

h1 {
  margin: 0 0 4px;
  font-size: 40px;
  font-weight: 600;
  letter-spacing: -0.045em;
  line-height: 1.1;
}

h2 {
  margin: 0 0 14px;
  font-size: 21px;
  font-weight: 600;
  letter-spacing: -0.02em;
  text-transform: none;
  color: var(--text);
}

a { color: var(--accent); }

.lead {
  margin: 8px 0 0;
  max-width: 36em;
  color: var(--muted);
  font-size: 17px;
  letter-spacing: -0.016em;
}

section { margin-top: 32px; }
main > section:first-of-type { margin-top: 28px; }

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.grid, .cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.button, button:not(.link):not(#theme-toggle) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: var(--control-h);
  border: 1px solid var(--border);
  background: transparent;
  color: var(--muted);
  border-radius: var(--control-radius);
  padding: 0 16px;
  text-decoration: none;
  font: inherit;
  font-size: 15px;
  font-weight: 500;
  letter-spacing: -0.01em;
  line-height: 1;
  cursor: pointer;
  box-shadow: none;
  transition: background 180ms ease, border-color 180ms ease, color 180ms ease;
}

.card {
  position: relative;
  display: block;
  min-height: 0;
  padding: 16px 40px 16px 16px;
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--border);
  border-radius: 12px;
  text-decoration: none;
  box-shadow: var(--shadow);
  transition: background 180ms ease, border-color 180ms ease, transform 180ms ease;
}

.table-list {
  display: flex;
  flex-direction: column;
}

.entity {
  position: relative;
  display: flex;
  align-items: baseline;
  gap: 16px;
  padding: 11px 32px 11px 12px;
  background: transparent;
  color: var(--text);
  border: 1px solid transparent;
  border-radius: 10px;
  text-decoration: none;
  box-shadow: inset 0 -1px 0 var(--border);
  transition: background 180ms ease, border-color 180ms ease, box-shadow 180ms ease;
}

.entity::after, .card::after {
  content: "";
  position: absolute;
  top: 50%;
  right: 12px;
  width: 6px;
  height: 6px;
  border-top: 1.5px solid var(--chevron);
  border-right: 1.5px solid var(--chevron);
  transform: translateY(-50%) rotate(45deg);
  opacity: 0;
  transition: opacity 180ms ease, transform 180ms ease;
}

.button:hover, button:hover {
  background: var(--surface-hover);
  color: var(--text);
}

.card:hover {
  background: var(--surface-hover);
  border-color: var(--border);
  transform: translateY(-1px);
}

.entity:hover {
  background: var(--surface-hover);
  border-color: var(--border);
  box-shadow: none;
}

.entity:last-child { box-shadow: none; }

.entity:hover::after, .card:hover::after,
.entity:focus-visible::after, .card:focus-visible::after {
  opacity: 1;
  transform: translateY(-50%) translateX(2px) rotate(45deg);
}

.primary, button.primary, a.primary {
  background: var(--accent);
  border-color: transparent;
  color: var(--accent-text);
}

.primary:hover, button.primary:hover, a.primary:hover {
  background: var(--accent-hover);
  border-color: transparent;
  color: var(--accent-text);
}

.actions .button,
.actions .button.primary {
  height: var(--control-h);
  min-width: 132px;
  padding: 0 16px;
  border-radius: var(--control-radius);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  box-shadow: none;
  font-size: 15px;
}

.actions .button.primary { background: var(--surface-hover); }

.actions .button:hover,
.actions .button.primary:hover {
  background: var(--surface-hover);
  border-color: var(--border);
  color: var(--text);
}

.danger, button.danger {
  background: transparent;
  color: var(--danger);
  box-shadow: none;
  border: 1px solid var(--danger);
}

.danger:hover, button.danger:hover { background: transparent; color: var(--danger); }

.card strong, .card span { display: block; }

.entity strong, .card strong {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text);
}

.entity strong { flex: 0 0 168px; }

.entity span, .card span {
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 400;
  line-height: 1.35;
  letter-spacing: -0.01em;
}

.entity span { margin-top: 0; }

#theme-toggle {
  width: 32px;
  height: 32px;
  margin-left: 8px;
  padding: 0;
  font-size: 15px;
  color: var(--text);
  background: transparent;
  border: 0;
  box-shadow: none;
}

.admin {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px 20px;
  margin-top: 32px;
  padding: 16px 18px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  box-shadow: none;
}

.admin h2 { margin: 0 0 2px; font-size: 15px; }
.admin p { margin: 0; max-width: 520px; color: var(--muted); font-size: 13px; }
.admin .button { flex: 0 0 auto; }

.panel, .record, .scroll {
  background: var(--surface);
  border-radius: 18px;
  box-shadow: var(--shadow);
}

.panel, .record { padding: 28px; }
.panel { margin-top: 16px; }
.record { max-width: 560px; margin-top: 24px; }
.danger-panel { box-shadow: var(--shadow); }
.panel p { margin: 0 0 16px; color: var(--muted); font-size: 15px; }

.flash {
  padding: 14px 18px;
  border-radius: 14px;
  margin: 0 0 24px;
  background: var(--surface);
  color: var(--text);
  box-shadow: var(--shadow);
  font-size: 15px;
}

.flash.error { color: var(--danger); }

label {
  display: block;
  margin: 0 0 18px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--muted);
}

input, select {
  display: block;
  width: 100%;
  height: var(--control-h);
  margin-top: 8px;
  padding: 0 14px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background-color: var(--field);
  color: var(--text);
  font: inherit;
  font-size: 15px;
  line-height: var(--control-h);
  letter-spacing: -0.016em;
  transition: border-color 160ms ease, box-shadow 160ms ease;
}

select {
  appearance: none;
  -webkit-appearance: none;
  padding-right: 40px;
  background-image: var(--caret);
  background-repeat: no-repeat;
  background-position: right 16px center;
  background-size: 12px 8px;
}

input:hover, select:hover { border-color: var(--muted); }

input:focus, select:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 4px var(--focus);
}

button:focus-visible, a:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px var(--focus);
}

input[readonly] { color: var(--muted); background: var(--bg); }
::placeholder { color: var(--muted); opacity: 1; }

.check { display: flex; gap: 10px; align-items: center; color: var(--text); font-size: 15px; font-weight: 400; }
.check input { width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }

form.inline {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: end;
  margin: 24px 0 8px;
}

form.inline label { margin: 0; flex: 1 1 200px; }
form.inline input, form.inline select { width: 100%; }
form.inline button, .record button { width: auto; margin-top: 0; }

.scroll { overflow-x: auto; margin-top: 12px; }

table {
  border-collapse: collapse;
  width: 100%;
  font-size: 14px;
  background: var(--surface);
  font-variant-numeric: tabular-nums;
}

th, td {
  padding: 14px 16px;
  border-bottom: 1px solid var(--border);
  text-align: left;
  vertical-align: middle;
  white-space: nowrap;
  background: transparent;
  color: var(--text);
}

th {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: -0.01em;
  text-transform: none;
}

tbody tr:hover td { background: var(--surface-hover); }

.title-row {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
}

.row-actions { display: flex; gap: 16px; align-items: center; }
.row-actions form { margin: 0; }
.row-actions a { font-weight: 400; text-decoration: none; }
.row-actions a:hover { text-decoration: underline; }

button.link {
  border: 0;
  background: transparent;
  color: var(--danger);
  padding: 0;
  border-radius: 0;
  box-shadow: none;
  font-weight: 400;
}

button.link:hover { background: transparent; text-decoration: underline; }

.back { margin: 0 0 14px; }
.back a { color: var(--accent); text-decoration: none; font-size: 14px; }
.back a:hover { text-decoration: underline; }

@media (max-width: 800px) {
  .grid, .cards { grid-template-columns: 1fr; }
  .entity { flex-direction: column; gap: 2px; align-items: flex-start; }
  .entity strong { flex-basis: auto; }
  header, main { padding-left: 20px; padding-right: 20px; }
  h1 { font-size: 32px; }
}

  </style>
  <script>
    try {
      var storedTheme = localStorage.getItem("theme");
      var theme = storedTheme || (matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "day");
      document.documentElement.setAttribute("data-theme", theme);
    } catch (error) {}
  </script>
</head>
<body>
  <header>
    <a class="brand" href="{{ url_for('home') }}">Hospital records</a>
    <nav>
      <a href="{{ url_for('home') }}" {% if request.endpoint == 'home' %}class="active" aria-current="page"{% endif %}>Home</a>
      <a href="{{ url_for('reports') }}" {% if request.endpoint in ('reports', 'report') %}class="active" aria-current="page"{% endif %}>Reports</a>
      <a href="{{ url_for('search') }}" {% if request.endpoint == 'search' %}class="active" aria-current="page"{% endif %}>Search</a>
      <a href="{{ url_for('setup') }}" {% if request.endpoint == 'setup' %}class="active" aria-current="page"{% endif %}>Setup</a>
      <button type="button" id="theme-toggle" aria-label="Switch to night mode">☾</button>
    </nav>
  </header>
  <main>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <p class="flash {{ category }}">{{ message }}</p>
      {% endfor %}
    {% endwith %}
    {% block body %}{% endblock %}
  </main>
  <script>
    (function () {
      var button = document.getElementById("theme-toggle");
      function paint() {
        var night = document.documentElement.getAttribute("data-theme") === "night";
        button.textContent = night ? "☾" : "☀";
        button.setAttribute("aria-label", night ? "Switch to day mode" : "Switch to night mode");
      }
      paint();
      button.addEventListener("click", function () {
        var next = document.documentElement.getAttribute("data-theme") === "night" ? "day" : "night";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("theme", next);
        paint();
      });
    })();
  </script>
</body>
</html>
''',
    'index.html': '''{% extends "base.html" %}
{% block body %}
<h1>Home</h1>

{% if not status.ready %}
<section class="admin">
  <div>
    <h2>Set up the database first</h2>
    {% if status.error %}
      <p>The database is not reachable. Connect to the school VPN, then create the tables and load the sample rows.</p>
    {% elif status.missing %}
      <p>The hospital tables are not in this account yet. Create them, then load the sample rows. Table pages stay closed until that is done.</p>
    {% else %}
      <p>The tables exist, but they have no rows. Load the sample records before opening a table.</p>
    {% endif %}
  </div>
  <a class="button primary" href="{{ url_for('setup') }}">Open setup</a>
</section>
{% else %}
<section>
  <h2>Tables</h2>
  <label class="table-pick">
    Open a table
    <select aria-label="Open a table" onchange="if (this.value) window.location = this.value">
      <option value="" selected disabled>Select a table</option>
      {% for key, meta in tables.items() %}
        <option value="{{ url_for('show_table', name=key) }}">{{ meta.label }}</option>
      {% endfor %}
    </select>
  </label>
</section>

<section>
  <h2>Daily lookups</h2>
  <div class="actions">
    <a class="button primary" href="{{ url_for('search') }}">Search patients</a>
    <a class="button" href="{{ url_for('reports') }}">Reports</a>
  </div>
</section>

<section class="admin">
  <div>
    <h2>Database setup</h2>
    <p>Create tables, load sample rows, or remove them. These change the account.</p>
  </div>
  <a class="button" href="{{ url_for('setup') }}">Open setup</a>
</section>
{% endif %}
{% endblock %}''',
    'setup.html': '''{% extends "base.html" %}
{% block body %}
<h1>Setup</h1>
<p class="lead">These actions change the hospital tables in this Oracle account. Create builds the empty tables. Sample rows load only when those tables are empty and their ids start at 1.</p>

<section class="panel danger-panel">
  <h2>Drop tables</h2>
  <p>Removes the hospital tables. Related tables are cleared first: {{ drop_order | join(', ') | lower }}.</p>
  <form method="post">
    <input type="hidden" name="action" value="drop">
    <label class="check"><input type="checkbox" name="confirm" value="yes" required> I understand this deletes the hospital tables in this account.</label>
    <button class="danger" type="submit">Drop tables</button>
  </form>
</section>

<section class="panel">
  <h2>Create tables</h2>
  <p>Builds the nine hospital tables if they are not already there.</p>
  <form method="post">
    <input type="hidden" name="action" value="create">
    <button type="submit">Create tables</button>
  </form>
</section>

<section class="panel">
  <h2>Load sample records</h2>
  <p>Inserts the sample hospital rows. Run this on empty tables.</p>
  <form method="post">
    <input type="hidden" name="action" value="populate">
    <button type="submit">Load sample records</button>
  </form>
</section>
{% endblock %}
''',
    'search.html': '''{% extends "base.html" %}
{% block body %}
<h1>Search patients</h1>
<p class="lead">Match a first name, a last name, or both. Leave a box blank to ignore that part of the name.</p>
<form class="inline" method="post">
  <label>First name <input name="first_name" value="{{ request.form.get('first_name', '') }}"></label>
  <label>Last name <input name="last_name" value="{{ request.form.get('last_name', '') }}"></label>
  <button class="primary" type="submit">Search</button>
</form>
{% if rows is not none %}
  <h2>{{ rows | length }} match{{ '' if rows | length == 1 else 'es' }}</h2>
  {% include "rows.html" %}
{% endif %}
{% endblock %}
''',
    'reports.html': '''{% extends "base.html" %}
{% block body %}
<h1>Reports</h1>
<p class="lead">Shifts, current admissions, and medication stock.</p>
<div class="cards">
  {% for report_id, title, note, sql in reports %}
    <a class="card" href="{{ url_for('report', report_id=report_id) }}">
      <strong>{{ title }}</strong>
      <span>{{ note }}</span>
    </a>
  {% endfor %}
</div>
{% endblock %}
''',
    'report.html': '''{% extends "base.html" %}
{% block body %}
<p class="back"><a href="{{ url_for('reports') }}">All reports</a></p>
<h1>{{ title }}</h1>
<p class="lead">{{ note }}</p>
{% include "rows.html" %}
{% endblock %}
''',
    'table.html': '''{% extends "base.html" %}
{% block body %}
<p class="back"><a href="{{ url_for('home') }}">Home</a></p>
<div class="title-row">
  <h1>{{ meta.label }}</h1>
  <a class="button primary" href="{{ url_for('create_row', name=table) }}">Add record</a>
</div>
<p class="lead">{{ rows | length }} record{{ '' if rows | length == 1 else 's' }}. Update and delete use the primary key{% if meta.pk | length > 1 %}: {{ meta.pk | join(' and ') | lower }}{% else %}.{% endif %}</p>
<div class="scroll">
  <table>
    <thead>
      <tr>
        {% for column in columns %}
          <th>{{ column | lower }}</th>
        {% endfor %}
        <th></th>
      </tr>
    </thead>
    <tbody>
      {% for row in rows %}
        <tr>
          {% for column in columns %}
            <td>{{ display(row[column]) }}</td>
          {% endfor %}
          <td class="row-actions">
            <a href="{{ url_for('edit_row', name=table) }}?{{ pk_query(table, row) }}">Update</a>
            <form method="post" action="{{ url_for('delete_row', name=table) }}" onsubmit="return confirm('Delete this record?');">
              {% for key in meta.pk %}
                <input type="hidden" name="{{ key }}" value="{{ display(row[key]) }}">
              {% endfor %}
              <button type="submit" class="link">Delete</button>
            </form>
          </td>
        </tr>
      {% else %}
        <tr><td colspan="{{ (columns | length) + 1 }}">No records. Create the tables and load the sample data from Setup if this table is missing.</td></tr>
      {% endfor %}
    </tbody>
  </table>
</div>
{% endblock %}
''',
    'form.html': '''{% extends "base.html" %}
{% block body %}
<p class="back"><a href="{{ url_for('show_table', name=table) }}">{{ meta.label }}</a></p>
<h1>{{ title }}</h1>
<form class="record" method="post">
  {% for field in fields %}
    {% set current = display(values.get(field.name)) %}
    {% set locked = mode == 'edit' and (field.name in meta.pk or not field.editable) %}
    <label>
      {{ field.name | lower }}
      {% if field.choices %}
        <select name="{{ field.name }}">
          {% if not field.required %}<option value=""></option>{% endif %}
          {% for choice in field.choices %}
            <option value="{{ choice }}" {% if current == choice %}selected{% endif %}>{{ choice }}</option>
          {% endfor %}
        </select>
      {% else %}
        <input
          name="{{ field.name }}"
          value="{{ current }}"
          {% if field.kind == 'int' %}inputmode="numeric"{% endif %}
          {% if locked %}readonly{% endif %}
          {% if field.kind == 'date' %}placeholder="2026-10-05 07:00:00"{% endif %}
        >
      {% endif %}
    </label>
  {% endfor %}
  <button class="primary" type="submit">{% if mode == 'new' %}Add record{% else %}Save changes{% endif %}</button>
</form>
{% endblock %}
''',
    'rows.html': '''<div class="scroll">
  <table>
    <thead>
      <tr>
        {% for column in columns %}
          <th>{{ column | lower }}</th>
        {% endfor %}
      </tr>
    </thead>
    <tbody>
      {% for row in rows %}
        <tr>
          {% for column in columns %}
            <td>{{ display(row[column]) }}</td>
          {% endfor %}
        </tr>
      {% else %}
        <tr><td colspan="{{ columns | length or 1 }}">No records.</td></tr>
      {% endfor %}
    </tbody>
  </table>
</div>
''',
}

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.jinja_loader = DictLoader(PAGES)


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
