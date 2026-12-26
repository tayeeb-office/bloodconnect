"""Volunteer registration, admin approval and donors added by the admin."""
import sqlite3
from dataclasses import replace
from datetime import timedelta

import pytest
import seed
from helpers import DAY, HOSPITAL, donor, donor_row, request, request_row

from donors.registry import (DonorForm, RegistryError, add_donor_by_admin, load_donors, pending_volunteers,
                             register_volunteer, review_volunteer)
from engine.backtracking import solve
from engine.model import build_problem
from engine.validator import validate

FORM = DonorForm("Demo", "01XXXXXXXXX", "O+", 25, 60)


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript((seed.ROOT / "docs" / "schema.sql").read_text(encoding="utf-8"))
    connection.execute("INSERT INTO users (user_id, email, password_hash, role) VALUES "
                       "('ADMIN','a@x.test','x','admin'), ('HOSP','h@x.test','x','hospital')")
    yield connection
    connection.close()


def matched(db):
    result = solve(build_problem(load_donors(db), [HOSPITAL], [request("R1", "O+")]))
    return [d.donor_id for d in result.assignment.values()], list(result.unmatched.values())


def test_volunteer_is_matched_only_after_approval(db):
    donor_id = register_volunteer(db, "v@x.test", "x", FORM, DAY)
    assert pending_volunteers(db) == [(donor_id, "Demo", "O+")]
    donors, reasons = matched(db)
    assert donors == [] and "not approved by admin" in reasons[0]
    review_volunteer(db, "ADMIN", donor_id, approve=True)
    assert matched(db)[0] == [donor_id] and pending_volunteers(db) == []


def test_rejected_volunteer_is_never_matched_or_reviewed_again(db):
    donor_id = register_volunteer(db, "v@x.test", "x", FORM, DAY)
    review_volunteer(db, "ADMIN", donor_id, approve=False)
    assert matched(db)[0] == []
    with pytest.raises(RegistryError):
        review_volunteer(db, "ADMIN", donor_id, approve=True)


def test_donor_added_by_admin_is_ready_at_once(db):
    assert matched(db)[0] == []
    donor_id = add_donor_by_admin(db, "ADMIN", FORM, DAY)
    assert matched(db)[0] == [donor_id]


def test_only_an_admin_can_approve_or_add(db):
    donor_id = register_volunteer(db, "v@x.test", "x", FORM, DAY)
    with pytest.raises(RegistryError):
        review_volunteer(db, "HOSP", donor_id, approve=True)
    with pytest.raises(RegistryError):
        add_donor_by_admin(db, "HOSP", FORM, DAY)
    assert len(pending_volunteers(db)) == 1


@pytest.mark.parametrize("change", [{"name": " "}, {"blood_group": "C+"}, {"age": 0}, {"available_days": "never"},
                                    {"last_donation_date": DAY + timedelta(days=1)}])
def test_bad_form_saves_nothing(db, change):
    with pytest.raises(RegistryError):
        register_volunteer(db, "v@x.test", "x", replace(FORM, **change), DAY)
    assert db.execute("SELECT COUNT(*) FROM donors").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM users WHERE role = 'donor'").fetchone()[0] == 0


def test_one_email_registers_once(db):
    register_volunteer(db, "v@x.test", "x", FORM, DAY)
    with pytest.raises(RegistryError):
        register_volunteer(db, "v@x.test", "x", FORM, DAY)


def test_approval_does_not_skip_the_medical_rules(db):
    for change in ({"age": 17}, {"weight_kg": 45}, {"has_illness": True}, {"last_donation_date": DAY - timedelta(days=119)}):
        add_donor_by_admin(db, "ADMIN", replace(FORM, **change), DAY)
    assert matched(db)[0] == []


def test_every_step_is_in_the_audit_log(db):
    donor_id = register_volunteer(db, "v@x.test", "x", FORM, DAY)
    review_volunteer(db, "ADMIN", donor_id, approve=True)
    add_donor_by_admin(db, "ADMIN", FORM, DAY)
    assert [r[0] for r in db.execute("SELECT action FROM audit_log ORDER BY rowid")] == [
        "volunteer_registered", "donor_approved", "donor_added"]


@pytest.mark.parametrize("status, broken", [("approved", 0), ("pending", 1), ("rejected", 1)])
def test_validator_checks_the_approval_too(status, broken):
    row = donor_row(donor("D1", "O+")) | {"approval_status": status}
    assert len(validate([("R1", 1, "D1")], [row], [request_row(request("R1", "O+"))])) == broken
