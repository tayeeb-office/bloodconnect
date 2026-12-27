"""BloodConnect API. Start it with: python run_web.py   (test page: http://127.0.0.1:8000/docs)

Log in first with POST /api/auth/login. The browser then keeps the login in a cookie.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Literal, Optional

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import matching, security
from api.db import ROOT, connect, rows
from donors.registry import (DonorForm, RegistryError, add_donor_by_admin, pending_volunteers, register_volunteer,
                             review_volunteer)

COOKIE = "bloodconnect_session"
WEB = ROOT / "web"
BloodGroup = Literal["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
Algorithm = Literal["backtracking", "forward_checking", "ac3", "ac3_mrv"]

app = FastAPI(title="BloodConnect API", version="0.5")
app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")


# --- what the client sends ----------------------------------------------------
class Login(BaseModel):
    email: str
    password: str = Field(max_length=200)


class NewRequest(BaseModel):
    blood_group: BloodGroup
    units: int = Field(ge=1, le=10)
    urgency: Literal["critical", "urgent", "normal"]
    needed_date: date


class MatchOptions(BaseModel):
    algorithm: Algorithm = "ac3_mrv"


class NewDonor(BaseModel):
    name: str = Field(max_length=100)
    phone: str = Field(max_length=30)
    blood_group: BloodGroup
    age: int
    weight_kg: int
    area: str = Field("", max_length=100)
    district: str = Field("Dhaka", max_length=50)
    has_illness: bool = False
    last_donation_date: Optional[date] = None
    available_days: Literal["any_day", "weekdays", "weekends"] = "any_day"


class NewVolunteer(NewDonor):
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)


# --- shared parts -------------------------------------------------------------
class User(BaseModel):
    user_id: str
    email: str
    role: str


def get_db():
    db = connect()
    try:
        yield db
    finally:
        db.close()


def get_today() -> date:
    return date.today()


def current_user(db=Depends(get_db), token: Optional[str] = Cookie(None, alias=COOKIE)) -> User:
    found = security.session_user(db, token) if token else None
    if found is None:
        raise HTTPException(401, "please log in")
    return User(user_id=found[0], email=found[1], role=found[2])


def need_role(role: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role != role:
            raise HTTPException(403, f"only for the role: {role}")
        return user
    return check


def hospital_of(db, user: User) -> dict:
    found = rows(db, "SELECT hospital_id, name FROM hospitals WHERE user_id = ?", (user.user_id,))
    if not found:
        raise HTTPException(403, "this login has no hospital")
    return found[0]


def own_request(db, user: User, request_id: str) -> dict:
    """The request, if this user may see it. Other hospitals get the same answer as for a wrong id."""
    found = rows(db, "SELECT * FROM requests WHERE request_id = ?", (request_id,))
    if not found or (user.role != "admin" and found[0]["hospital_id"] != hospital_of(db, user)["hospital_id"]):
        raise HTTPException(404, "request not found")
    return found[0]


def hospital_or_admin(user: User = Depends(current_user)) -> User:
    if user.role not in ("hospital", "admin"):
        raise HTTPException(403, "only for hospitals and admins")
    return user


# --- login --------------------------------------------------------------------
@app.post("/api/auth/login", tags=["login"])
def login(form: Login, request: Request, response: Response, db=Depends(get_db)):
    found = db.execute("SELECT user_id, password_hash, role FROM users WHERE email = ? AND is_active = 1",
                       (form.email.strip().lower(),)).fetchone()
    correct = security.check_password(form.password, found[1] if found else security.NO_USER_HASH)
    if not found or not correct:
        raise HTTPException(401, "wrong email or password")
    response.set_cookie(COOKIE, security.start_session(db, found[0]), max_age=security.SESSION_HOURS * 3600,
                        httponly=True, samesite="strict", secure=request.url.scheme == "https")
    return {"role": found[2]}


@app.post("/api/auth/logout", tags=["login"])
def logout(response: Response, db=Depends(get_db), token: Optional[str] = Cookie(None, alias=COOKIE)):
    if token:
        security.end_session(db, token)
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/me", tags=["login"])
def me(user: User = Depends(current_user), db=Depends(get_db)):
    extra = {}
    if user.role == "hospital":
        extra = {"hospital": hospital_of(db, user)["name"]}
    elif user.role == "donor":
        extra = rows(db, "SELECT donor_id, name, approval_status FROM donors WHERE user_id = ?", (user.user_id,))[0]
    return {"email": user.email, "role": user.role, **extra}


# --- requests and matching ------------------------------------------------------
@app.post("/api/requests", status_code=201, tags=["requests"])
def create_request(form: NewRequest, user: User = Depends(need_role("hospital")), db=Depends(get_db),
                   today: date = Depends(get_today)):
    if form.needed_date < today:
        raise HTTPException(422, "the needed date is in the past")
    hospital = hospital_of(db, user)
    db.execute("BEGIN IMMEDIATE")
    try:
        last = db.execute("SELECT MAX(CAST(SUBSTR(request_id, 2) AS INTEGER)) FROM requests").fetchone()[0] or 0
        request_id = f"R{last + 1:03d}"
        db.execute("INSERT INTO requests (request_id, hospital_id, blood_group, units, urgency, needed_date) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (request_id, hospital["hospital_id"], form.blood_group, form.units,
                                                 form.urgency, form.needed_date.isoformat()))
        db.execute("INSERT INTO audit_log (log_id, user_id, action, entity, entity_id) VALUES (?, ?, 'request_created', "
                   "'request', ?)", (uuid.uuid4().hex, user.user_id, request_id))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return own_request(db, user, request_id)


@app.get("/api/requests", tags=["requests"])
def list_requests(user: User = Depends(hospital_or_admin), db=Depends(get_db)):
    """A hospital sees its own requests, an admin sees all."""
    sql = ("SELECT r.request_id, r.blood_group, r.units, r.urgency, r.needed_date, r.status, h.name AS hospital, "
           f"(SELECT COUNT(*) FROM matches m WHERE m.request_id = r.request_id AND m.status IN {matching.ACTIVE}) AS matched "
           "FROM requests r JOIN hospitals h ON h.hospital_id = r.hospital_id {} ORDER BY r.created_at DESC, r.request_id DESC")
    if user.role == "admin":
        return rows(db, sql.replace("{}", ""))
    return rows(db, sql.replace("{}", "WHERE r.hospital_id = ?"), (hospital_of(db, user)["hospital_id"],))


@app.get("/api/requests/{request_id}", tags=["requests"])
def get_request(request_id: str, user: User = Depends(hospital_or_admin), db=Depends(get_db)):
    return {**own_request(db, user, request_id), "result": matching.match_result(db, request_id)}


@app.post("/api/requests/{request_id}/match", tags=["requests"])
def match_request(request_id: str, options: MatchOptions = MatchOptions(), user: User = Depends(hospital_or_admin),
                  db=Depends(get_db), today: date = Depends(get_today)):
    """Find donors with the CSP, A* travel time and the ML willingness score."""
    own_request(db, user, request_id)
    try:
        run = matching.run_match(db, request_id, user.user_id, options.algorithm, today)
    except matching.MatchingError as error:
        raise HTTPException(409, str(error)) from error
    lines = matching.match_result(db, request_id)
    for line in lines:
        if line["status"] == "unmatched":
            line["reason"] = run["reasons"].get(line["unit_no"], "")
    del run["reasons"]
    return {**own_request(db, user, request_id), "run": run, "result": lines}


# --- donors ---------------------------------------------------------------------
def donor_form(data: NewDonor) -> DonorForm:
    return DonorForm(**data.model_dump(exclude={"email", "password"}))


@app.post("/api/volunteers", status_code=201, tags=["donors"])
def register(form: NewVolunteer, db=Depends(get_db), today: date = Depends(get_today)):
    """Anyone can register. The volunteer waits for an admin."""
    try:
        donor_id = register_volunteer(db, form.email.strip().lower(), security.hash_password(form.password),
                                      donor_form(form), today)
    except RegistryError as error:
        raise HTTPException(422, str(error)) from error
    return {"donor_id": donor_id, "approval_status": "pending"}


@app.get("/api/volunteers/pending", tags=["donors"])
def list_pending(_: User = Depends(need_role("admin")), db=Depends(get_db)):
    return [{"donor_id": d, "name": n, "blood_group": g} for d, n, g in pending_volunteers(db)]


@app.post("/api/volunteers/{donor_id}/{decision}", tags=["donors"])
def review(donor_id: str, decision: Literal["approve", "reject"], admin: User = Depends(need_role("admin")),
           db=Depends(get_db)):
    try:
        review_volunteer(db, admin.user_id, donor_id, decision == "approve")
    except RegistryError as error:
        raise HTTPException(409, str(error)) from error
    return {"donor_id": donor_id, "approval_status": "approved" if decision == "approve" else "rejected"}


@app.post("/api/donors", status_code=201, tags=["donors"])
def add_donor(form: NewDonor, admin: User = Depends(need_role("admin")), db=Depends(get_db),
              today: date = Depends(get_today)):
    """The admin adds a donor directly: approved at once."""
    try:
        donor_id = add_donor_by_admin(db, admin.user_id, donor_form(form), today)
    except RegistryError as error:
        raise HTTPException(422, str(error)) from error
    return {"donor_id": donor_id, "approval_status": "approved"}


# --- web pages ------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def login_page():
    return FileResponse(WEB / "login.html")


@app.get("/hospital", include_in_schema=False)
def hospital_page():
    return FileResponse(WEB / "hospital.html")
