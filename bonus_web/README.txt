CPS510 Bonus GUI
Tkinter window for the hospital database. python-oracledb thin mode.
No JDBC jar and no Oracle client.

What the window does
- Setup: Drop tables, Create tables, Load sample records
- Home: open each of the 9 tables
- Each table: view rows, add a record, update a record, delete a record
- Search: find a patient by first name, last name, or both
- Reports: doctors on shift, patients still admitted, medication inventory
- Exit: close the window

The 9 tables are Department, Room, Employee, Doctor, Patient, Medication,
Prescription, Patient admission, and Staff scheduling.
Sample rows are the same records used in CPS510_A9.py.

Requirements
- Python 3
- TMU VPN, or a local Oracle database
- pip install oracledb

Login
Do not put your real password in this folder.
Either set the variables before you run:

    export DB_USER=your_username
    export DB_PASSWORD=your_password

Or put DB_USER and DB_PASSWORD in CPS510_A9.py in the project folder.
The school DSN is orsrv1.cs.torontomu.ca:1521/orcldb.
Override it with DB_DSN if your SQL Developer connection uses a different service.

Run
From the project folder, with the VPN connected:

    python3 bonus_web/app.py

Open Setup first if the account does not already have the tables and sample rows.
Create tables, then Load sample records, then use Home.
