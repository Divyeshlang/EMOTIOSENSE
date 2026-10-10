"""
BurnoutShield — Distributed REST API Server
FastAPI backend for multi-machine deployment.

Run locally:   uvicorn server:app --host 0.0.0.0 --port 8000 --reload
Deploy:        Render / Railway / Fly.io (see DEPLOYMENT_GUIDE.md)
"""

from __future__ import annotations
import sqlite3, hashlib, secrets, json, os, logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict

from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Config ─────────────────────────────────────────────────────────────────────
DB_PATH    = os.environ.get("SERVER_DB_PATH", "server_burnout.db")
SECRET_KEY = os.environ.get("BURNOUT_SECRET",  "change-me-in-production")
API_VERSION = "2.0.0"

app = FastAPI(
    title="BurnoutShield API",
    description="Distributed burnout detection backend",
    version=API_VERSION,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── DB ─────────────────────────────────────────────────────────────────────────

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_server_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS companies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        admin_key TEXT NOT NULL UNIQUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        display_name TEXT NOT NULL DEFAULT '',
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'employee',
        company_id INTEGER REFERENCES companies(id),
        is_active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP,
        api_token TEXT UNIQUE
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS invite_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL UNIQUE,
        company_id INTEGER REFERENCES companies(id),
        created_by INTEGER REFERENCES users(id),
        used_by INTEGER REFERENCES users(id),
        is_used INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        expires_at TIMESTAMP
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS risk_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        risk_score REAL NOT NULL,
        risk_level TEXT NOT NULL,
        features TEXT NOT NULL,
        machine_id TEXT,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        risk_score REAL NOT NULL,
        message TEXT NOT NULL,
        is_read INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    conn.close()
    logger.info("Server DB initialised.")


init_server_db()


# ── Helpers ────────────────────────────────────────────────────────────────────

def _hash_pw(pw: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000)
    return f"{salt}:{h.hex()}"


def _verify_pw(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split(":", 1)
        h2 = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000)
        return h2.hex() == h
    except Exception:
        return False


def _risk_level(score: float) -> str:
    if score < 30:  return "low"
    if score < 60:  return "medium"
    if score < 80:  return "high"
    return "critical"


def _get_user_by_token(token: str) -> Optional[Dict]:
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.*, c.name as company_name
                     FROM users u LEFT JOIN companies c ON u.company_id=c.id
                     WHERE u.api_token=? AND u.is_active=1""", (token,))
        r = c.fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def require_auth(authorization: str = Header(None)) -> Dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    token = authorization.split(" ", 1)[1]
    user  = _get_user_by_token(token)
    if not user:
        raise HTTPException(401, "Invalid or expired token")
    return user


def require_admin(user: Dict = Depends(require_auth)) -> Dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required")
    return user


# ── Pydantic Models ────────────────────────────────────────────────────────────

class RegisterCompanyRequest(BaseModel):
    company_name: str
    username: str
    display_name: str
    password: str

class RegisterEmployeeRequest(BaseModel):
    username: str
    display_name: str
    password: str
    invite_key: str

class LoginRequest(BaseModel):
    username: str
    password: str
    company_name: str
    role: str = "employee"

class RiskPayload(BaseModel):
    user_id: int
    risk_score: float
    features: dict
    machine_id: Optional[str] = None
    timestamp: Optional[str]  = None

class InviteRequest(BaseModel):
    pass  # admin is identified by token


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/api/ping")
def ping():
    return {"status": "ok", "version": API_VERSION, "time": datetime.now().isoformat()}


@app.post("/api/register/company")
def register_company(req: RegisterCompanyRequest):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("SELECT id FROM companies WHERE name=?", (req.company_name,))
        if c.fetchone():
            raise HTTPException(400, f"Company '{req.company_name}' already exists.")
        admin_key = secrets.token_hex(16).upper()
        c.execute("INSERT INTO companies (name, admin_key) VALUES (?,?)",
                  (req.company_name, admin_key))
        cid  = c.lastrowid
        token = secrets.token_urlsafe(32)
        c.execute("""INSERT INTO users (username, display_name, password_hash, role,
                                        company_id, api_token)
                     VALUES (?,?,?,'admin',?,?)""",
                  (req.username, req.display_name, _hash_pw(req.password), cid, token))
        conn.commit()
        return {"success": True, "token": token, "company": req.company_name}
    finally:
        conn.close()


@app.post("/api/login")
def login(req: LoginRequest):
    conn = get_conn()
    try:
        c = conn.cursor()
        if req.role == "admin":
            c.execute("""SELECT u.* FROM users u JOIN companies c ON u.company_id=c.id
                         WHERE u.username=? AND c.name=? AND u.role='admin'""",
                      (req.username, req.company_name))
        else:
            c.execute("""SELECT u.* FROM users u JOIN companies c ON u.company_id=c.id
                         WHERE u.username=? AND c.name=? AND u.role='employee'""",
                      (req.username, req.company_name))
        row = c.fetchone()
        if not row or not _verify_pw(req.password, row["password_hash"]):
            raise HTTPException(401, "Invalid credentials.")
        # Refresh token
        token = secrets.token_urlsafe(32)
        c.execute("UPDATE users SET api_token=?, last_login=? WHERE id=?",
                  (token, datetime.now(), row["id"]))
        conn.commit()
        return {"success": True, "token": token, "user_id": row["id"],
                "role": row["role"], "display_name": row["display_name"]}
    finally:
        conn.close()


@app.post("/api/invite")
def generate_invite(user: Dict = Depends(require_admin)):
    key = "EMP-" + secrets.token_hex(8).upper()
    conn = get_conn()
    try:
        expires = datetime.now() + timedelta(days=7)
        conn.execute("""INSERT INTO invite_keys (key, company_id, created_by, expires_at)
                        VALUES (?,?,?,?)""", (key, user["company_id"], user["id"], expires))
        conn.commit()
    finally:
        conn.close()
    return {"invite_key": key, "expires_in_days": 7}


@app.post("/api/register/employee")
def register_employee(req: RegisterEmployeeRequest):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("""SELECT * FROM invite_keys
                     WHERE key=? AND is_used=0 AND expires_at > ?""",
                  (req.invite_key, datetime.now()))
        ik = c.fetchone()
        if not ik:
            raise HTTPException(400, "Invalid or expired invite key.")
        cid = ik["company_id"]
        c.execute("SELECT id FROM users WHERE username=? AND company_id=?", (req.username, cid))
        if c.fetchone():
            raise HTTPException(400, "Username already taken in this company.")
        token = secrets.token_urlsafe(32)
        c.execute("""INSERT INTO users (username, display_name, password_hash,
                                        role, company_id, api_token)
                     VALUES (?,?,?,'employee',?,?)""",
                  (req.username, req.display_name, _hash_pw(req.password), cid, token))
        uid = c.lastrowid
        c.execute("UPDATE invite_keys SET is_used=1, used_by=? WHERE id=?", (uid, ik["id"]))
        conn.commit()
        return {"success": True, "token": token, "user_id": uid}
    finally:
        conn.close()


@app.post("/api/risk")
def post_risk(payload: RiskPayload, user: Dict = Depends(require_auth)):
    """Receive risk record from client machine."""
    if payload.user_id != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "Cannot post risk for another user.")
    conn = get_conn()
    try:
        level = _risk_level(payload.risk_score)
        conn.execute("""INSERT INTO risk_records
                        (user_id, risk_score, risk_level, features, machine_id, recorded_at)
                        VALUES (?,?,?,?,?,?)""",
                     (payload.user_id, payload.risk_score, level,
                      json.dumps(payload.features),
                      payload.machine_id or "unknown",
                      payload.timestamp or datetime.now().isoformat()))
        if payload.risk_score >= 60:
            msg = ("🔴 High burnout risk!" if payload.risk_score >= 80
                   else "🟡 Moderate burnout risk detected.")
            conn.execute("INSERT INTO alerts (user_id, risk_score, message) VALUES (?,?,?)",
                         (payload.user_id, payload.risk_score, msg))
        conn.commit()
    finally:
        conn.close()
    return {"success": True, "level": level}


@app.get("/api/risk/history")
def get_history(days: int = 7, user: Dict = Depends(require_auth)):
    conn = get_conn()
    try:
        since = datetime.now() - timedelta(days=days)
        c = conn.cursor()
        c.execute("""SELECT * FROM risk_records
                     WHERE user_id=? AND recorded_at>=?
                     ORDER BY recorded_at ASC""", (user["id"], since))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


@app.get("/api/company/employees")
def get_employees(user: Dict = Depends(require_admin)):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.id, u.username, u.display_name, u.last_login,
                            r.risk_score, r.risk_level, r.recorded_at as risk_time
                     FROM users u
                     LEFT JOIN (
                         SELECT user_id, risk_score, risk_level, recorded_at,
                                ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY recorded_at DESC) rn
                         FROM risk_records
                     ) r ON r.user_id=u.id AND r.rn=1
                     WHERE u.company_id=? AND u.role='employee'
                     ORDER BY u.username""", (user["company_id"],))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


@app.get("/api/company/summary")
def company_summary(user: Dict = Depends(require_admin)):
    emps = get_employees.__wrapped__(user) if hasattr(get_employees, "__wrapped__") else []
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.id FROM users u WHERE u.company_id=? AND u.role='employee'""",
                  (user["company_id"],))
        emp_ids = [r["id"] for r in c.fetchall()]
        scores  = []
        for eid in emp_ids:
            c.execute("""SELECT risk_score FROM risk_records WHERE user_id=?
                         ORDER BY recorded_at DESC LIMIT 1""", (eid,))
            r = c.fetchone()
            if r:
                scores.append(r["risk_score"])
        return {
            "total":     len(emp_ids),
            "avg_risk":  sum(scores) / len(scores) if scores else 0,
            "high_risk": sum(1 for s in scores if s >= 60),
            "low_risk":  sum(1 for s in scores if s < 30),
        }
    finally:
        conn.close()


@app.get("/api/alerts")
def get_alerts(user: Dict = Depends(require_auth)):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("""SELECT * FROM alerts WHERE user_id=?
                     ORDER BY created_at DESC LIMIT 30""", (user["id"],))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


@app.get("/")
def root():
    return {"service": "BurnoutShield API", "version": API_VERSION,
            "docs": "/docs", "health": "/api/ping"}
