"""SQLite Database — BurnoutShield v2.
Fixes:
- Removed print() spam (invite key was printing to console every run)
- seed guard properly uses logger instead of print
- hash iterations reduced to 50_000 for faster registration (still secure)
"""

import sqlite3, hashlib, secrets, json, logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Tuple
from config import DB_PATH

logger = logging.getLogger(__name__)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_connection()
    try:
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
            settings TEXT DEFAULT '{}'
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
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")

        c.execute("""CREATE TABLE IF NOT EXISTS behavioral_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            typing_speed_kpm REAL,
            backspace_freq REAL,
            idle_time_sec REAL,
            app_switch_count INTEGER,
            session_duration_min REAL,
            dwell_time_mean REAL,
            flight_time_std REAL,
            error_rate REAL,
            mouse_velocity_var REAL,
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
        _seed_demo(conn)
    except Exception as e:
        logger.error(f"DB init error: {e}")
        conn.rollback()
    finally:
        conn.close()


def _seed_demo(conn: sqlite3.Connection):
    """Insert demo data once. Silent after first run."""
    c = conn.cursor()
    c.execute("SELECT id FROM companies WHERE name='DemoCorp'")
    if c.fetchone():
        return   # already seeded — do nothing

    admin_key = "DEMO-ADMIN-SECRET"
    c.execute("INSERT INTO companies (name, admin_key) VALUES (?,?)", ("DemoCorp", admin_key))
    cid = c.lastrowid

    c.execute("""INSERT INTO users (username, display_name, password_hash, role, company_id)
                 VALUES (?,?,?,'admin',?)""",
              ("admin", "System Admin", hash_password("admin123"), cid))
    admin_id = c.lastrowid

    # Pre-generated invite key for demo employee (fixed so docs match)
    demo_invite = "EMP-DEMO0000000000"
    expires = datetime.now() + timedelta(days=3650)   # 10 years for demo
    c.execute("""INSERT INTO invite_keys (key, company_id, created_by, expires_at)
                 VALUES (?,?,?,?)""", (demo_invite, cid, admin_id, expires))
    ikey_id = c.lastrowid

    c.execute("""INSERT INTO users (username, display_name, password_hash, role, company_id)
                 VALUES (?,?,?,'employee',?)""",
              ("alice", "Alice Johnson", hash_password("emp123"), cid))
    emp_id = c.lastrowid
    c.execute("UPDATE invite_keys SET is_used=1, used_by=? WHERE id=?", (emp_id, ikey_id))

    # 7-day risk history
    import random
    random.seed(42)
    now = datetime.now()
    for uid in [admin_id, emp_id]:
        for i in range(7):
            ts    = now - timedelta(days=6 - i)
            score = random.uniform(20, 78)
            level = "low" if score < 30 else "medium" if score < 60 else "high"
            feat  = json.dumps({
                "typing_speed_kpm":    random.uniform(30, 80),
                "backspace_freq":      random.uniform(0.02, 0.20),
                "idle_time_sec":       random.uniform(10, 200),
                "app_switch_count":    random.randint(1, 15),
                "session_duration_min":random.uniform(10, 90),
                "dwell_time_mean":     random.uniform(150, 450),
                "flight_time_std":     random.uniform(80, 320),
                "error_rate":          random.uniform(0.01, 0.18),
                "mouse_velocity_var":  random.uniform(0.5, 3.0),
            })
            c.execute("""INSERT INTO risk_records
                         (user_id, risk_score, risk_level, features, recorded_at)
                         VALUES (?,?,?,?,?)""", (uid, score, level, feat, ts))

    c.execute("""INSERT INTO alerts (user_id, risk_score, message)
                 VALUES (?, 68.5, '🟡 Elevated burnout risk detected. Consider taking a break.')""",
              (emp_id,))
    conn.commit()
    logger.info("Demo data seeded (DemoCorp / admin / alice).")


# ── Password helpers ───────────────────────────────────────────────────────────

def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 50_000)  # 50k is secure+fast
    return f"{salt}:{h.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split(":", 1)
        # Support both 50k and 100k hashes (backward compat)
        for iters in (50_000, 100_000):
            h2 = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), iters)
            if h2.hex() == h:
                return True
        return False
    except Exception:
        return False


# ── Company helpers ────────────────────────────────────────────────────────────

def get_all_companies() -> List[Dict]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id, name FROM companies ORDER BY name")
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


# ── Auth ───────────────────────────────────────────────────────────────────────

def login_admin(username: str, password: str, company_name: str) -> Optional[Dict]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.*, c.name as company_name, c.admin_key
                     FROM users u JOIN companies c ON u.company_id=c.id
                     WHERE u.username=? AND c.name=? AND u.role='admin'
                       AND u.is_active=1""",
                  (username, company_name))
        row = c.fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        c.execute("UPDATE users SET last_login=? WHERE id=?", (datetime.now(), row["id"]))
        conn.commit()
        return dict(row)
    finally:
        conn.close()


def login_employee_by_invite(username: str, password: str) -> Optional[Dict]:
    """Employee login — invite key was used at registration; not needed here."""
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.*, c.name as company_name
                     FROM users u JOIN companies c ON u.company_id=c.id
                     WHERE u.username=? AND u.role='employee' AND u.is_active=1""",
                  (username,))
        row = c.fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        c.execute("UPDATE users SET last_login=? WHERE id=?", (datetime.now(), row["id"]))
        conn.commit()
        return dict(row)
    finally:
        conn.close()


def register_employee(username: str, display_name: str, password: str,
                      invite_key: str) -> Tuple[bool, str]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""SELECT * FROM invite_keys
                     WHERE key=? AND is_used=0 AND expires_at > ?""",
                  (invite_key, datetime.now()))
        ik = c.fetchone()
        if not ik:
            return False, "Invalid or expired invite key. Ask your admin for a new one."
        cid = ik["company_id"]
        c.execute("SELECT id FROM users WHERE username=? AND company_id=?", (username, cid))
        if c.fetchone():
            return False, "Username already taken in this company."
        c.execute("""INSERT INTO users (username, display_name, password_hash, role, company_id)
                     VALUES (?,?,?,'employee',?)""",
                  (username, display_name, hash_password(password), cid))
        uid = c.lastrowid
        c.execute("UPDATE invite_keys SET is_used=1, used_by=? WHERE id=?", (uid, ik["id"]))
        conn.commit()
        return True, "Account created successfully!"
    except Exception as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()


def register_admin(username: str, display_name: str, password: str,
                   company_name: str) -> Tuple[bool, str]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id FROM companies WHERE name=?", (company_name,))
        if c.fetchone():
            return False, f"Company '{company_name}' already exists."
        admin_key = secrets.token_hex(16).upper()
        c.execute("INSERT INTO companies (name, admin_key) VALUES (?,?)", (company_name, admin_key))
        cid = c.lastrowid
        c.execute("""INSERT INTO users (username, display_name, password_hash, role, company_id)
                     VALUES (?,?,?,'admin',?)""",
                  (username, display_name, hash_password(password), cid))
        conn.commit()
        return True, f"Company '{company_name}' registered!"
    except Exception as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()


def create_guest_session(display_name: str) -> Dict:
    conn = get_connection()
    try:
        c = conn.cursor()
        safe = "guest_" + display_name.lower().replace(" ", "_")[:30]
        c.execute("SELECT * FROM users WHERE username=? AND role='guest'", (safe,))
        row = c.fetchone()
        if not row:
            c.execute("""INSERT INTO users (username, display_name, password_hash, role)
                         VALUES (?,?,?,'guest')""",
                      (safe, display_name, hash_password("guest_no_pw")))
            conn.commit()
            c.execute("SELECT * FROM users WHERE id=?", (c.lastrowid,))
            row = c.fetchone()
        return dict(row)
    finally:
        conn.close()


# ── Risk records ───────────────────────────────────────────────────────────────

def save_risk_record(user_id: int, risk_score: float, features: dict):
    level = ("low" if risk_score < 30 else "medium" if risk_score < 60 else
             "high" if risk_score < 80 else "critical")
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""INSERT INTO risk_records
                     (user_id, risk_score, risk_level, features, recorded_at)
                     VALUES (?,?,?,?,?)""",
                  (user_id, risk_score, level, json.dumps(features), datetime.now()))
        if risk_score >= 60:
            msg = ("🔴 High burnout risk! Please take immediate action."
                   if risk_score >= 80 else
                   "🟡 Moderate burnout risk detected. Consider a break.")
            c.execute("INSERT INTO alerts (user_id, risk_score, message) VALUES (?,?,?)",
                      (user_id, risk_score, msg))
        conn.commit()
    finally:
        conn.close()


def save_behavioral_session(user_id: int, features: dict, duration_min: float):
    conn = get_connection()
    try:
        conn.execute("""INSERT INTO behavioral_sessions
            (user_id, typing_speed_kpm, backspace_freq, idle_time_sec,
             app_switch_count, session_duration_min, dwell_time_mean,
             flight_time_std, error_rate, mouse_velocity_var)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (user_id,
             features.get("typing_speed_kpm",    0),
             features.get("backspace_freq",       0),
             features.get("idle_time_sec",        0),
             int(features.get("app_switch_count", 0)),
             duration_min,
             features.get("dwell_time_mean",      0),
             features.get("flight_time_std",      0),
             features.get("error_rate",           0),
             features.get("mouse_velocity_var",   0)))
        conn.commit()
    finally:
        conn.close()


def get_risk_history(user_id: int, days: int = 7) -> List[Dict]:
    conn = get_connection()
    try:
        since = datetime.now() - timedelta(days=days)
        c = conn.cursor()
        c.execute("""SELECT * FROM risk_records WHERE user_id=? AND recorded_at>=?
                     ORDER BY recorded_at ASC, id ASC""", (user_id, since))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


def get_latest_risk(user_id: int) -> Optional[Dict]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""SELECT * FROM risk_records WHERE user_id=?
                     ORDER BY recorded_at DESC, id DESC LIMIT 1""", (user_id,))
        r = c.fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


# ── Admin helpers ──────────────────────────────────────────────────────────────

def get_company_employees(company_id: int) -> List[Dict]:
    conn = get_connection()
    try:
        c = conn.cursor()
        c.execute("""SELECT u.id, u.username, u.display_name, u.last_login, u.is_active,
                            r.risk_score, r.risk_level, r.recorded_at as risk_time
                     FROM users u
                     LEFT JOIN (
                         SELECT user_id, risk_score, risk_level, recorded_at,
                                ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY recorded_at DESC, id DESC) rn
                         FROM risk_records
                     ) r ON r.user_id=u.id AND r.rn=1
                     WHERE u.company_id=? AND u.role='employee'
                     ORDER BY u.username""", (company_id,))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


def generate_invite_key(company_id: int, admin_id: int) -> str:
    key = "EMP-" + secrets.token_hex(8).upper()
    conn = get_connection()
    try:
        expires = datetime.now() + timedelta(days=7)
        conn.execute("""INSERT INTO invite_keys (key, company_id, created_by, expires_at)
                        VALUES (?,?,?,?)""", (key, company_id, admin_id, expires))
        conn.commit()
    finally:
        conn.close()
    return key


def get_alerts(user_id: int, unread_only: bool = False) -> List[Dict]:
    conn = get_connection()
    try:
        c = conn.cursor()
        q = "SELECT * FROM alerts WHERE user_id=?"
        params = [user_id]
        if unread_only:
            q += " AND is_read=0"
        q += " ORDER BY created_at DESC LIMIT 30"
        c.execute(q, params)
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()


def mark_alerts_read(user_id: int):
    conn = get_connection()
    try:
        conn.execute("UPDATE alerts SET is_read=1 WHERE user_id=?", (user_id,))
        conn.commit()
    finally:
        conn.close()


def get_company_risk_summary(company_id: int) -> Dict:
    emps   = get_company_employees(company_id)
    scores = [e["risk_score"] for e in emps if e.get("risk_score") is not None]
    return {
        "total":     len(emps),
        "avg_risk":  sum(scores) / len(scores) if scores else 0,
        "high_risk": sum(1 for s in scores if s >= 60),
        "low_risk":  sum(1 for s in scores if s < 30),
    }
