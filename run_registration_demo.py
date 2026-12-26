"""Show how a new donor gets into the matching: volunteer -> admin approval -> match.

    python run_registration_demo.py

Uses a temporary database in memory, so nothing is saved. All people are invented.
"""
import sqlite3
from datetime import date
from pathlib import Path

from donors.registry import DonorForm, add_donor_by_admin, load_donors, pending_volunteers, register_volunteer, review_volunteer
from engine.backtracking import solve
from engine.model import Hospital, Request, build_problem

TODAY = date(2026, 12, 1)
HOSPITAL = Hospital("H1", "Demo Hospital Dhanmondi", "N30")
REQUEST = Request("R1", "H1", "O-", 2, "critical", TODAY)


def show_match(db):
    problem = build_problem(load_donors(db), [HOSPITAL], [REQUEST])
    result = solve(problem)
    for variable in problem.variables:
        donor = result.assignment.get(variable)
        text = f"{donor.donor_id} {donor.name} ({donor.blood_group})" if donor else result.unmatched[variable]
        print(f"   {variable.name}: {text}")
    print(f"   Matched {len(result.assignment)} of {len(problem.variables)} units\n")


def main():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript((Path(__file__).parent / "docs" / "schema.sql").read_text(encoding="utf-8"))
    db.execute("INSERT INTO users (user_id, email, password_hash, role) VALUES ('ADMIN', 'admin@demo.test', 'x', 'admin')")

    print("A hospital needs 2 units of O-.\n")
    print("1. A volunteer registers")
    volunteer = register_volunteer(db, "volunteer@demo.test", "x",
                                   DonorForm("Demo Volunteer", "01XXXXXXXXX", "O-", 25, 62, "Mirpur"), TODAY)
    print(f"   Waiting for admin: {pending_volunteers(db)}")
    show_match(db)

    print("2. The admin approves the volunteer")
    review_volunteer(db, "ADMIN", volunteer, approve=True)
    show_match(db)

    print("3. The admin adds another donor directly")
    add_donor_by_admin(db, "ADMIN", DonorForm("Demo Donor", "01XXXXXXXXX", "O-", 31, 70, "Uttara"), TODAY)
    show_match(db)

    print("Audit log: " + ", ".join(r[0] for r in db.execute("SELECT action FROM audit_log ORDER BY rowid")))


if __name__ == "__main__":
    main()
