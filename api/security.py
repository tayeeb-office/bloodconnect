"""Passwords and login sessions, with Python's standard library only."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

SESSION_HOURS = 12
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **SCRYPT).hex()}"


def check_password(password: str, saved: str) -> bool:
    salt, _, expected = saved.partition("$")
    try:
        found = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    except ValueError:            # the saved text is not one of our hashes
        return False
    return hmac.compare_digest(found.hex(), expected)


# Checked when the email does not exist, so the answer takes equally long.
NO_USER_HASH = hash_password(secrets.token_hex(16))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db, user_id: str) -> str:
    """Save a new session and return the secret value for the cookie."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    with db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
        db.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                   (_hash_token(token), user_id, (now + timedelta(hours=SESSION_HOURS)).isoformat()))
    return token


def end_session(db, token: str) -> None:
    with db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def session_user(db, token: str):
    """(user_id, email, role) of a valid session, or None."""
    return db.execute(
        "SELECT u.user_id, u.email, u.role FROM sessions s JOIN users u ON u.user_id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1",
        (_hash_token(token), datetime.now(timezone.utc).isoformat())).fetchone()
