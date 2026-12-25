"""Seed script, area map and database schema."""
import csv
import sqlite3
from collections import Counter

import pytest
import seed

from astar.area_map import build_area_map, distance_km, load_nodes, load_places, nearest_node

SCHEMA = seed.ROOT / "docs" / "schema.sql"


@pytest.mark.parametrize("size", seed.SIZES)
def test_seed_gives_the_files_in_the_repo(size):
    for name, rows in seed.build(size).items():
        assert seed.to_csv(rows) == (seed.OUT / size / name).read_bytes()


def test_nodes_are_unique_and_near_dhaka():
    nodes = load_nodes()
    assert 40 <= len(nodes) <= 60
    assert len({n["node_id"] for n in nodes}) == len({n["name"] for n in nodes}) == len(nodes)
    assert all(23.6 < n["lat"] < 24.05 and 90.2 < n["lon"] < 90.55 for n in nodes)


def test_distance_and_nearest_node():
    node = {n["name"]: n for n in load_nodes()}
    assert distance_km(node["Uttara"], node["Uttara"]) == 0
    assert distance_km({"lat": 23.0, "lon": 90.0}, {"lat": 24.0, "lon": 90.0}) == pytest.approx(111.19, abs=0.1)
    adabor = next(p for p in load_places() if p["place"] == "Adabor")
    assert nearest_node(adabor, load_nodes())[0]["name"] == "Shyamoli"


def test_every_area_is_mapped_or_left_out_for_a_known_reason():
    with open(seed.RAW, newline="", encoding="utf-8") as f:
        rows = build_area_map(list(csv.DictReader(f)))
    methods = Counter(r["method"] for r in rows)
    assert methods["not_recognised"] == 0
    assert sum(r["donors"] for r in rows) == 911
    assert all(bool(r["node_id"]) == (r["method"] in ("node", "nearest", "district_only")) for r in rows)


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA.read_text(encoding="utf-8"))
    connection.executescript("""
        INSERT INTO users (user_id, email, password_hash, role) VALUES ('U1','h@x.test','x','hospital'), ('U2','d@x.test','x','donor');
        INSERT INTO hospitals (hospital_id, user_id, name, node_id) VALUES ('H1','U1','Demo','N30');
        INSERT INTO donors (donor_id, user_id, name, blood_group) VALUES ('D1','U2','Demo Donor','O+');
        INSERT INTO requests (request_id, hospital_id, blood_group, units, urgency, needed_date)
            VALUES ('R1','H1','O+',2,'urgent','2026-12-01');
        INSERT INTO matches (match_id, request_id, unit_no, donor_id, donation_date, algorithm)
            VALUES ('M1','R1',1,'D1','2026-12-01','backtracking');
    """)
    yield connection
    connection.close()


def test_schema_has_the_planned_tables(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "donors", "hospitals", "requests", "matches", "audit_log"} <= tables


@pytest.mark.parametrize("sql", [
    "INSERT INTO matches (match_id, request_id, unit_no, donor_id, donation_date, algorithm) VALUES ('M2','R1',2,'D1','2026-12-01','backtracking')",
    "INSERT INTO donors (donor_id, name, blood_group) VALUES ('D2','X','C+')",
    "INSERT INTO requests (request_id, hospital_id, blood_group, units, urgency, needed_date) VALUES ('R2','NOPE','O+',1,'urgent','2026-12-01')",
    "INSERT INTO users (user_id, email, password_hash, role) VALUES ('U9','z@x.test','x','boss')",
])
def test_schema_blocks_bad_rows(db, sql):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql)


def test_declined_match_frees_the_donor(db):
    db.execute("UPDATE matches SET status = 'declined' WHERE match_id = 'M1'")
    db.execute("INSERT INTO matches (match_id, request_id, unit_no, donor_id, donation_date, algorithm) "
               "VALUES ('M2','R1',2,'D1','2026-12-01','backtracking')")
