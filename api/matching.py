"""Run the AI matching for one request in the database, and show the result."""
from __future__ import annotations

import uuid
from datetime import date

from api.db import rows
from astar.area_map import load_nodes
from donors.registry import load_donors
from engine.loader import to_hospital, to_request
from engine.matcher import match
from engine.model import build_problem
from engine.smart import MAX_TRAVEL_MINUTES, preference, row_travel_minutes, smart_rules
from engine.validator import validate

ACTIVE = "('proposed', 'accepted', 'donated')"
# Small limits, so a web page never waits long.
MAX_STEPS, STEPS_PER_UNIT = 3_000, 300
NODE_NAMES = {node["node_id"]: node["name"] for node in load_nodes()}


class MatchingError(Exception):
    """The request cannot be matched now. The message can be shown to the user."""


def settings(db) -> tuple[int, float]:
    saved = dict(db.execute("SELECT setting_key, setting_value FROM settings"))
    return int(saved.get("gap_days", 120)), float(saved.get("max_travel_minutes", MAX_TRAVEL_MINUTES))


def run_match(db, request_id: str, user_id: str, algorithm: str, today: date) -> dict:
    """Find donors for the empty units of one request and save them as 'proposed'.

    The CSP looks at ALL open requests together, so a normal request cannot take a donor that a
    critical request somewhere else needs. Only the matches of this one request are saved.
    """
    db.execute("BEGIN IMMEDIATE")     # nobody else can book a donor until we are done
    try:
        result = _match_and_save(db, request_id, user_id, algorithm, today)
        db.commit()
        return result
    except BaseException:
        db.rollback()
        raise


def _match_and_save(db, request_id, user_id, algorithm, today) -> dict:
    open_requests = rows(db, "SELECT * FROM requests WHERE status IN ('open', 'partly_matched') AND needed_date >= ?",
                         (today.isoformat(),))
    if request_id not in {r["request_id"] for r in open_requests}:
        raise MatchingError("this request is already fully matched, closed or in the past")
    hospitals = rows(db, "SELECT * FROM hospitals")
    donors = load_donors(db, today)
    gap_days, max_minutes = settings(db)
    problem = build_problem(donors, [to_hospital(h) for h in hospitals], [to_request(r) for r in open_requests],
                            smart_rules(max_minutes, gap_days), preference)
    filled = set(db.execute(f"SELECT request_id, unit_no FROM matches WHERE status IN {ACTIVE}"))
    problem.variables = [v for v in problem.variables if (v.request.request_id, v.unit_no) not in filled]

    result = match(problem, algorithm, MAX_STEPS, STEPS_PER_UNIT)
    found = {v: donor for v, donor in result.assignment.items() if v.request.request_id == request_id}
    _check(db, [(request_id, v.unit_no, donor.donor_id) for v, donor in found.items()], hospitals, gap_days, max_minutes)

    for variable, donor in found.items():
        minutes = problem.rules.travel_minutes(donor, problem.hospitals[variable.request.hospital_id])
        db.execute("INSERT INTO matches (match_id, request_id, unit_no, donor_id, donation_date, algorithm, travel_minutes) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (uuid.uuid4().hex, request_id, variable.unit_no, donor.donor_id,
                    variable.request.needed_date.isoformat(), algorithm, minutes))
        db.execute("UPDATE donors SET willingness_score = ? WHERE donor_id = ?", (donor.willingness, donor.donor_id))
    reasons = {v.unit_no: reason for v, reason in result.unmatched.items() if v.request.request_id == request_id}
    db.execute("UPDATE requests SET status = CASE WHEN ? = 0 THEN 'matched' WHEN EXISTS (SELECT 1 FROM matches WHERE "
               f"request_id = ? AND status IN {ACTIVE}) THEN 'partly_matched' ELSE 'open' END WHERE request_id = ?",
               (len(reasons), request_id, request_id))
    db.execute("INSERT INTO audit_log (log_id, user_id, action, entity, entity_id, details) VALUES (?,?,?,?,?,?)",
               (uuid.uuid4().hex, user_id, "match_run", "request", request_id,
                f"{algorithm}: {len(found)} new, {len(reasons)} empty"))
    return {"algorithm": algorithm, "new_matches": len(found), "reasons": reasons, "status": result.status,
            "steps": result.steps, "backtracks": result.backtracks, "runtime_ms": round(result.seconds * 1000, 1)}


def _check(db, new, hospitals, gap_days, max_minutes) -> None:
    """The independent validator looks at the new matches before they are saved."""
    donor_rows = rows(db, "SELECT *, CASE health_eligible WHEN 1 THEN 'none' ELSE 'not eligible' END AS health_issue FROM donors")
    ids = {donor_id for _, _, donor_id in new}
    saved = [m for m in db.execute(f"SELECT request_id, unit_no, donor_id FROM matches WHERE status IN {ACTIVE}")
             if m[2] in ids]
    problems = validate(new + saved, donor_rows, rows(db, "SELECT * FROM requests"), gap_days,
                        travel_minutes=row_travel_minutes(hospitals), max_travel_minutes=max_minutes)
    if problems:
        raise RuntimeError("the validator refused the match: " + "; ".join(problems))


def short_name(name: str) -> str:
    first, *rest = name.split()
    return f"{first} {rest[-1][0]}." if rest else first


def mask_phone(phone: str | None) -> str:
    return "" if not phone else f"{phone[:2]}XXX-XXX{phone[-3:]}"


def match_result(db, request_id: str) -> list[dict]:
    """One line per unit. Name, phone and exact area stay hidden until the donor accepts."""
    units = db.execute("SELECT units FROM requests WHERE request_id = ?", (request_id,)).fetchone()[0]
    matches = {m["unit_no"]: m for m in rows(
        db, "SELECT m.unit_no, m.status, m.travel_minutes, d.donor_id, d.name, d.phone, d.area, d.node_id, d.blood_group, "
            f"d.willingness_score FROM matches m JOIN donors d ON d.donor_id = m.donor_id WHERE m.request_id = ? "
            f"AND m.status IN {ACTIVE}", (request_id,))}
    lines = []
    for unit_no in range(1, units + 1):
        m = matches.get(unit_no)
        if m is None:
            lines.append({"unit_no": unit_no, "status": "unmatched"})
            continue
        open_contact = m["status"] in ("accepted", "donated")
        lines.append({
            "unit_no": unit_no, "status": m["status"], "donor_id": m["donor_id"], "blood_group": m["blood_group"],
            "donor": m["name"] if open_contact else short_name(m["name"]),
            "phone": m["phone"] if open_contact else mask_phone(m["phone"]),
            "area": m["area"] if open_contact else NODE_NAMES.get(m["node_id"], "unknown"),
            "travel_minutes": m["travel_minutes"], "willingness": m["willingness_score"],
        })
    return lines
