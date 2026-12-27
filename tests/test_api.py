"""The API from login to match, on a real demo database."""
import shutil
from datetime import date

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from api import matching  # noqa: E402
from api.db import connect  # noqa: E402
from api.demo import DEMO_PASSWORD, create_demo_database  # noqa: E402
from api.main import app, get_today  # noqa: E402

TODAY = date(2026, 12, 28)      # a Monday
VOLUNTEER = {"email": "new@demo.test", "password": "long-enough", "name": "New Volunteer", "phone": "01700000123",
             "blood_group": "AB-", "age": 25, "weight_kg": 60, "area": "Dhanmondi"}


@pytest.fixture(scope="session")
def fresh_database(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "demo.db"
    create_demo_database(path)
    return path


@pytest.fixture
def path(fresh_database, tmp_path, monkeypatch):
    copy = tmp_path / "demo.db"
    shutil.copy(fresh_database, copy)
    monkeypatch.setenv("BLOODCONNECT_DB", str(copy))
    app.dependency_overrides[get_today] = lambda: TODAY
    yield copy
    app.dependency_overrides.clear()


@pytest.fixture
def as_user(path):
    def login(email=None):
        client = TestClient(app)
        if email:
            answer = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
            assert answer.status_code == 200
        return client
    return login


def post_request(client, group="O+", units=2, urgency="normal", day="2026-12-28"):
    answer = client.post("/api/requests", json={"blood_group": group, "units": units, "urgency": urgency, "needed_date": day})
    assert answer.status_code == 201
    return answer.json()["request_id"]


def test_wrong_login_and_logout(as_user):
    client = as_user()
    for email in ("hospital1@demo.test", "nobody@demo.test"):
        assert client.post("/api/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    assert client.get("/api/me").status_code == 401
    client = as_user("hospital1@demo.test")
    assert client.get("/api/me").json() == {"email": "hospital1@demo.test", "role": "hospital", "hospital": "Demo Hospital Dhanmondi"}
    old_cookie = dict(client.cookies)
    client.post("/api/auth/logout")
    client.cookies.update(old_cookie)
    assert client.get("/api/me").status_code == 401


def test_passwords_and_cookies_are_not_saved_as_plain_text(as_user, path):
    client = as_user("admin@demo.test")
    dump = "\n".join(connect(path).iterdump())
    assert DEMO_PASSWORD not in dump and client.cookies["bloodconnect_session"] not in dump


@pytest.mark.parametrize("algorithm", ["backtracking", "forward_checking", "ac3", "ac3_mrv"])
def test_request_gets_a_match_with_travel_time_and_score(as_user, algorithm):
    client = as_user("hospital1@demo.test")
    request_id = post_request(client, "O-", 2, "critical")
    answer = client.post(f"/api/requests/{request_id}/match", json={"algorithm": algorithm}).json()
    assert answer["status"] == "matched" and answer["run"]["new_matches"] == 2
    for line in answer["result"]:
        assert line["status"] == "proposed" and line["blood_group"] == "O-"
        assert 0 < line["travel_minutes"] <= 60 and 0 < line["willingness"] < 1
        assert line["phone"].startswith("01XXX-XXX") and line["donor"].endswith(".")
    assert client.get(f"/api/requests/{request_id}").json()["result"] == answer["result"]
    assert client.post(f"/api/requests/{request_id}/match").status_code == 409


def test_contact_is_shown_after_the_donor_accepts(as_user, path):
    client = as_user("hospital1@demo.test")
    request_id = post_request(client, units=1)
    client.post(f"/api/requests/{request_id}/match")
    with connect(path) as db:
        db.execute("UPDATE matches SET status = 'accepted'")
        name, phone = db.execute("SELECT d.name, d.phone FROM matches m JOIN donors d ON d.donor_id = m.donor_id").fetchone()
    line = client.get(f"/api/requests/{request_id}").json()["result"][0]
    assert (line["donor"], line["phone"]) == (name, phone)


def test_one_donor_is_never_booked_twice(as_user, path):
    for number, day in ((1, "2026-12-28"), (2, "2026-12-28"), (3, "2026-12-30")):
        client = as_user(f"hospital{number}@demo.test")
        client.post(f"/api/requests/{post_request(client, 'O-', 10, day=day)}/match")
    used = [r[0] for r in connect(path).execute("SELECT donor_id FROM matches")]
    assert len(used) >= 5 and len(used) == len(set(used))


def test_too_few_donors_gives_a_reason_and_critical_goes_first(as_user):
    normal, critical = as_user("hospital1@demo.test"), as_user("hospital2@demo.test")
    normal_id, critical_id = post_request(normal, "O-", 10), post_request(critical, "O-", 10, "critical")
    first = normal.post(f"/api/requests/{normal_id}/match").json()
    empty = [line for line in first["result"] if line["status"] == "unmatched"]
    assert empty and all(line["reason"] for line in empty)
    # The normal request came first, but it left the donors that the critical request needs.
    second = critical.post(f"/api/requests/{critical_id}/match").json()
    assert second["run"]["new_matches"] > first["run"]["new_matches"]


def test_failed_match_saves_nothing(as_user, path, monkeypatch):
    client = as_user("hospital1@demo.test")
    request_id = post_request(client)
    monkeypatch.setattr(matching, "validate", lambda *a, **k: ["broken rule"])
    with pytest.raises(RuntimeError):
        client.post(f"/api/requests/{request_id}/match")
    assert connect(path).execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 0


def test_hospitals_cannot_see_or_match_each_others_requests(as_user):
    request_id = post_request(as_user("hospital1@demo.test"))
    other = as_user("hospital2@demo.test")
    assert other.get(f"/api/requests/{request_id}").status_code == 404
    assert other.post(f"/api/requests/{request_id}/match").status_code == 404
    assert other.get("/api/requests").json() == []
    assert len(as_user("admin@demo.test").get("/api/requests").json()) == 1


@pytest.mark.parametrize("change", [{"units": 0}, {"units": 11}, {"blood_group": "C+"}, {"urgency": "now"},
                                    {"needed_date": "2026-12-27"}])
def test_bad_requests_are_refused(as_user, change):
    good = {"blood_group": "O+", "units": 1, "urgency": "normal", "needed_date": "2026-12-28"}
    assert as_user("hospital1@demo.test").post("/api/requests", json=good | change).status_code == 422


def test_volunteer_waits_until_the_admin_approves(as_user, path):
    public, admin = as_user(), as_user("admin@demo.test")
    donor_id = public.post("/api/volunteers", json=VOLUNTEER).json()["donor_id"]
    assert donor_id in [v["donor_id"] for v in admin.get("/api/volunteers/pending").json()]
    assert connect(path).execute("SELECT node_id FROM donors WHERE donor_id = ?", (donor_id,)).fetchone() == ("N30",)
    volunteer = as_user()
    volunteer.post("/api/auth/login", json={"email": VOLUNTEER["email"], "password": VOLUNTEER["password"]})
    assert volunteer.get("/api/me").json()["approval_status"] == "pending"
    assert admin.post(f"/api/volunteers/{donor_id}/approve").json()["approval_status"] == "approved"
    assert volunteer.get("/api/me").json()["approval_status"] == "approved"
    assert admin.post(f"/api/volunteers/{donor_id}/approve").status_code == 409
    assert public.post("/api/volunteers", json=VOLUNTEER).status_code == 422       # same email again


def test_admin_adds_a_donor(as_user):
    donor = {k: v for k, v in VOLUNTEER.items() if k not in ("email", "password")}
    assert as_user("admin@demo.test").post("/api/donors", json=donor).json()["approval_status"] == "approved"


def test_each_role_has_its_own_actions(as_user):
    hospital, admin, public = as_user("hospital1@demo.test"), as_user("admin@demo.test"), as_user()
    donor = as_user("volunteer@demo.test")
    new = {"blood_group": "O+", "units": 1, "urgency": "normal", "needed_date": "2026-12-28"}
    for client, code in ((admin, 403), (donor, 403), (public, 401)):
        assert client.post("/api/requests", json=new).status_code == code
    for client, code in ((hospital, 403), (donor, 403), (public, 401)):
        assert client.get("/api/volunteers/pending").status_code == code
        assert client.post("/api/volunteers/D0912/approve").status_code == code
    assert donor.get("/api/requests").status_code == 403


def test_pages_open(as_user):
    client = as_user()
    for page in ("/", "/hospital", "/docs", "/static/api.js"):
        assert client.get(page).status_code == 200
