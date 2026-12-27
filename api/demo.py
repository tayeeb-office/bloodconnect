"""Fill a new database with the 911 demo donors, 10 demo hospitals and demo logins."""
from datetime import date

from api.db import connect, create_tables
from api.security import hash_password
from donors.registry import DonorForm, register_volunteer
from engine.loader import load_rows

DEMO_PASSWORD = "demo1234"     # only for the demo on your own laptop


def create_demo_database(path) -> None:
    donors, hospitals, _ = load_rows("large")     # its requests are in the past, so they are not used
    db = connect(path)
    create_tables(db)
    password = hash_password(DEMO_PASSWORD)
    with db:
        db.execute("INSERT INTO users (user_id, email, password_hash, role) VALUES ('U-ADMIN', 'admin@demo.test', ?, 'admin')",
                   (password,))
        for number, hospital in enumerate(hospitals, 1):
            user_id = f"U-{hospital['hospital_id']}"
            db.execute("INSERT INTO users (user_id, email, password_hash, role) VALUES (?, ?, ?, 'hospital')",
                       (user_id, f"hospital{number}@demo.test", password))
            db.execute("INSERT INTO hospitals (hospital_id, user_id, name, node_id) VALUES (?, ?, ?, ?)",
                       (hospital["hospital_id"], user_id, hospital["name"], hospital["node_id"]))
        db.executemany(
            "INSERT INTO donors (donor_id, name, phone, gender, blood_group, age, weight_kg, health_eligible, district, area, "
            "node_id, last_donation_date, total_donations, available_days, max_travel_km, reported_unreachable, "
            "has_second_phone, past_requests, past_accepted, approval_status, added_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'approved', 'seed')",
            [(d["donor_id"], d["name"], d["phone_1"], d["gender"], d["blood_group"], d["age"], d["weight_kg"],
              d["health_eligible"], d["district"], d["area"], d["node_id"] or None, d["last_donation_date"] or None,
              d["total_donations"], d["available_days"], d["max_travel_km"], d["reported_unreachable"],
              int(bool(d["phone_2"])), d["past_requests"], d["past_accepted"]) for d in donors])
    # One volunteer who still waits for the admin.
    register_volunteer(db, "volunteer@demo.test", password,
                       DonorForm("Demo Volunteer", "01XXXXXX000", "O-", 25, 62, "Mirpur"), date.today())
    db.close()
