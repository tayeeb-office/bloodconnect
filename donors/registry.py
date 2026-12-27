"""How a person becomes a donor.

1. A volunteer registers. The donor is saved as 'pending' and the matcher ignores them.
2. An admin approves or rejects the volunteer. Only approved donors can be matched.
3. An admin can also add a donor directly. That donor is approved at once and has no login.

Every step is written to audit_log. The functions work on a SQLite connection that already has
docs/schema.sql. api/main.py calls the same steps.
"""
from __future__ import annotations

import sqlite3
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Optional

from astar.area_map import area_locator
from engine.compatibility import BLOOD_GROUPS
from engine.model import Donor
from ml.score import willingness

MIN_AGE, MAX_AGE, MIN_WEIGHT_KG = 18, 60, 50
AVAILABLE_DAYS = ("any_day", "weekdays", "weekends")


class RegistryError(Exception):
    """The step is not allowed or the form is not valid. The message can be shown to the user."""


@dataclass(frozen=True)
class DonorForm:
    """What a volunteer (or the admin) fills in."""
    name: str
    phone: str
    blood_group: str
    age: int
    weight_kg: int
    area: str = ""
    district: str = "Dhaka"
    has_illness: bool = False
    last_donation_date: Optional[date] = None   # None = never donated
    available_days: str = "any_day"


def register_volunteer(db: sqlite3.Connection, email: str, password_hash: str, form: DonorForm,
                       today: Optional[date] = None) -> str:
    """Create a login and a pending donor. Returns the donor id."""
    _check_form(form, today or date.today())
    if "@" not in email:
        raise RegistryError("email is not valid")
    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        raise RegistryError("this email is already registered")
    user_id = "U-" + uuid.uuid4().hex
    with db:
        db.execute("INSERT INTO users (user_id, email, password_hash, role) VALUES (?, ?, ?, 'donor')",
                   (user_id, email, password_hash))
        donor_id = _insert_donor(db, form, user_id, "pending", "volunteer")
        _log(db, user_id, "volunteer_registered", donor_id)
    return donor_id


def add_donor_by_admin(db: sqlite3.Connection, admin_id: str, form: DonorForm,
                       today: Optional[date] = None) -> str:
    """Admin adds a donor directly: approved at once, no login. Returns the donor id."""
    _check_admin(db, admin_id)
    _check_form(form, today or date.today())
    with db:
        donor_id = _insert_donor(db, form, None, "approved", "admin")
        _log(db, admin_id, "donor_added", donor_id)
    return donor_id


def review_volunteer(db: sqlite3.Connection, admin_id: str, donor_id: str, approve: bool) -> None:
    """Admin approves or rejects a pending volunteer."""
    _check_admin(db, admin_id)
    status = "approved" if approve else "rejected"
    with db:
        changed = db.execute("UPDATE donors SET approval_status = ? WHERE donor_id = ? AND approval_status = 'pending'",
                             (status, donor_id)).rowcount
        if changed != 1:
            raise RegistryError(f"{donor_id} is not waiting for approval")
        _log(db, admin_id, f"donor_{status}", donor_id)


def pending_volunteers(db: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """(donor_id, name, blood_group) of everyone waiting for the admin."""
    return db.execute("SELECT donor_id, name, blood_group FROM donors WHERE approval_status = 'pending' "
                      "ORDER BY donor_id").fetchall()


def load_donors(db: sqlite3.Connection, today: Optional[date] = None) -> list[Donor]:
    """Donors for the matching engine. Pending ones are included: the engine removes them and says why.

    Each donor also gets the ML willingness score and the days already promised to a saved match.
    """
    today = today or date.today()
    booked = defaultdict(list)
    for donor_id, day in db.execute("SELECT donor_id, donation_date FROM matches "
                                    "WHERE status IN ('proposed', 'accepted', 'donated')"):
        booked[donor_id].append(date.fromisoformat(day))
    rows = db.execute("SELECT donor_id, name, blood_group, health_eligible, last_donation_date, available_days, "
                      "area, node_id, approval_status, total_donations, max_travel_km, reported_unreachable, "
                      "has_second_phone, past_requests, past_accepted FROM donors WHERE is_available = 1 ORDER BY donor_id")
    return [Donor(donor_id=r[0], name=r[1], blood_group=r[2], health_eligible=bool(r[3]),
                  last_donation_date=date.fromisoformat(r[4]) if r[4] else None, available_days=r[5],
                  area=r[6] or "", node_id=r[7], approved=r[8] == "approved",
                  willingness=_score(r, today), booked_days=tuple(booked[r[0]])) for r in rows]


def _score(r, today: date) -> float:
    days = (today - date.fromisoformat(r[4])).days if r[4] else -1
    return willingness({"total_donations": r[9] if r[4] else 0, "days_since_last_donation": days,
                        "available_days": r[5], "max_travel_km": r[10], "reported_unreachable": r[11],
                        "has_second_phone": r[12], "past_requests": r[13], "past_accepted": r[14]})


def _check_admin(db, user_id):
    row = db.execute("SELECT role, is_active FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if row != ("admin", 1):
        raise RegistryError("only an active admin can do this")


def _check_form(form: DonorForm, today: date) -> None:
    if not form.name.strip() or not form.phone.strip():
        raise RegistryError("name and phone are required")
    if form.blood_group not in BLOOD_GROUPS:
        raise RegistryError("blood group is not valid")
    if form.available_days not in AVAILABLE_DAYS:
        raise RegistryError("available days is not valid")
    if not 0 < form.age < 120 or not 0 < form.weight_kg < 400:
        raise RegistryError("age or weight is not valid")
    if form.last_donation_date and form.last_donation_date > today:
        raise RegistryError("last donation date is in the future")


def _insert_donor(db, form: DonorForm, user_id, status, added_by) -> str:
    # Same id style as the seeded donors: D0911 is followed by D0912.
    last = db.execute("SELECT MAX(CAST(SUBSTR(donor_id, 2) AS INTEGER)) FROM donors").fetchone()[0] or 0
    donor_id = f"D{last + 1:04d}"
    healthy = MIN_AGE <= form.age <= MAX_AGE and form.weight_kg >= MIN_WEIGHT_KG and not form.has_illness
    node = area_locator()(form.district, form.area.strip() or "Unknown")[0]   # None = location unknown
    db.execute(
        "INSERT INTO donors (donor_id, user_id, name, phone, blood_group, age, weight_kg, health_eligible, district, "
        "area, node_id, last_donation_date, total_donations, available_days, approval_status, added_by) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (donor_id, user_id, form.name.strip(), form.phone.strip(), form.blood_group, form.age, form.weight_kg,
         int(healthy), form.district, form.area.strip(), node["node_id"] if node else None,
         form.last_donation_date.isoformat() if form.last_donation_date else None,
         1 if form.last_donation_date else 0, form.available_days, status, added_by))
    return donor_id


def _log(db, user_id, action, donor_id):
    db.execute("INSERT INTO audit_log (log_id, user_id, action, entity, entity_id) VALUES (?, ?, ?, 'donor', ?)",
               (uuid.uuid4().hex, user_id, action, donor_id))
