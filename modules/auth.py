"""
modules/auth.py
───────────────
Simple in-process user store with hashed passwords and per-user portfolio state.
"""
import hashlib

# In-memory user DB: username → {password_hash, paper_state, live_state}
_USERS: dict = {}

PAPER_START = 7_500.0
LIVE_START  = 4_200.0


def _hash(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def _new_user_record(username: str, password: str) -> dict:
    return {
        "password_hash": _hash(password),
        "paper": {
            "portfolio_value": PAPER_START,
            "daily_pnl": 0.0,
            "cash": PAPER_START,
            "positions": {},   # symbol → {qty, avg_entry}
            "orders": [],
        },
        "live": {
            "portfolio_value": LIVE_START,
            "daily_pnl": 0.0,
            "cash": LIVE_START,
            "positions": {},
            "orders": [],
        },
    }


def register(username: str, password: str) -> tuple[bool, str]:
    username = username.strip().lower()
    if not username or not password:
        return False, "Username and password cannot be empty."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    if username in _USERS:
        return False, "Username already taken."
    _USERS[username] = _new_user_record(username, password)
    return True, "Account created."


def authenticate(username: str, password: str) -> tuple[bool, str]:
    username = username.strip().lower()
    user = _USERS.get(username)
    if not user:
        return False, "Invalid username or password."
    if user["password_hash"] != _hash(password):
        return False, "Invalid username or password."
    return True, "OK"


def get_state(username: str, is_live: bool) -> dict:
    username = username.strip().lower()
    user = _USERS.get(username)
    if not user:
        raise KeyError(f"User {username!r} not found.")
    return user["live"] if is_live else user["paper"]
