"""Browser interface for BurnoutShield.

The original PyQt desktop client remains available through ``main.py``. This
module reuses its SQLite and ML modules while exposing browser-safe workflows.
"""
from __future__ import annotations

import csv
from html import escape as esc
import io
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import database as db
from config import APP_NAME, APP_VERSION, MODEL_PATH

logger = logging.getLogger("burnoutshield.web")
BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
SESSION_COOKIE = "burnoutshield_session"
SESSION_MAX_AGE = 60 * 60 * 12

app = FastAPI(title=f"{APP_NAME} Web", version=APP_VERSION)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

# Optional deployment/testing override; absent means the original desktop DB.
if os.environ.get("BURNOUT_WEB_DB_PATH"):
    db.DB_PATH = os.environ["BURNOUT_WEB_DB_PATH"]

# This is a single-process local SQLite application, matching the original
# desktop deployment model. Tokens are random, HttpOnly browser sessions.
_sessions: dict[str, dict[str, Any]] = {}
_sessions_lock = threading.Lock()
_ml_engine = None
_ml_error: str | None = None
_ml_lock = threading.Lock()


class LoginPayload(BaseModel):
    username: str = ""
    password: str = ""
    company_name: str = ""
    role: str = "employee"


class GuestPayload(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)


class EmployeeRegistration(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=256)
    confirm_password: str = Field(min_length=8, max_length=256)
    invite_key: str = Field(min_length=1, max_length=80)


class AdminRegistration(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=256)
    confirm_password: str = Field(min_length=8, max_length=256)


class MonitoringPayload(BaseModel):
    features: dict[str, float]


@app.on_event("startup")
def startup() -> None:
    Path(db.DB_PATH).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    db.init_db()
    threading.Thread(target=_load_model, name="burnout-ml-loader", daemon=True).start()


def _load_model() -> None:
    global _ml_engine, _ml_error
    try:
        # Use the shipped pickle directly. The desktop engine has a fallback
        # trainer for missing/corrupt files; this web migration intentionally
        # refuses that path so it cannot silently create different predictions.
        import pickle
        import numpy as np
        from ml_engine import BurnoutMLEngine
        model_path = Path(MODEL_PATH)
        if not model_path.is_file():
            raise FileNotFoundError(f"The bundled trained model is missing: {model_path}")
        with model_path.open("rb") as model_file:
            model = pickle.load(model_file)
        model.predict(np.zeros((1, 9)))
        engine = BurnoutMLEngine.__new__(BurnoutMLEngine)
        engine.model_path = str(model_path)
        engine.model = model
        with _ml_lock:
            _ml_engine, _ml_error = engine, None
        logger.info("Browser ML engine ready")
    except Exception as exc:  # surfaced to the UI as a retryable service error
        logger.exception("Could not load the existing model")
        with _ml_lock:
            _ml_error = str(exc)


def _safe_user(user: dict[str, Any]) -> dict[str, Any]:
    return {k: user.get(k) for k in (
        "id", "username", "display_name", "role", "company_id", "company_name"
    )}


def _current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in to continue.")
    with _sessions_lock:
        session = _sessions.get(token)
        if session and session["expires_at"] <= time.monotonic():
            _sessions.pop(token, None)
            session = None
    if not session:
        raise HTTPException(401, "Your session expired. Please sign in again.")
    return session["user"]


def _admin(request: Request) -> dict[str, Any]:
    user = _current_user(request)
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin access required.")
    return user


def _issue_session(response: Response, request: Request, user: dict[str, Any]) -> dict[str, Any]:
    token = secrets.token_urlsafe(32)
    with _sessions_lock:
        _sessions[token] = {"user": _safe_user(user),
                            "expires_at": time.monotonic() + SESSION_MAX_AGE}
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True,
        secure=request.url.scheme == "https", samesite="lax", path="/"
    )
    return _safe_user(user)


def _parse_record(record: dict[str, Any]) -> dict[str, Any]:
    result = dict(record)
    raw = result.get("features")
    if isinstance(raw, str):
        try:
            result["features"] = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            result["features"] = {}
    return result


def _export_filename(user: dict[str, Any], suffix: str) -> str:
    username = re.sub(r"[^A-Za-z0-9_-]+", "_", str(user.get("username") or "user")).strip("_") or "user"
    return f"burnout_{username}.{suffix}"


def _model():
    with _ml_lock:
        engine, err = _ml_engine, _ml_error
    if engine is None:
        detail = "The existing model is still loading." if err is None else f"Model could not be loaded: {err}"
        raise HTTPException(503, detail)
    return engine


def _feature_payload(features: dict[str, float]) -> dict[str, float]:
    from ml_engine import FEATURE_NAMES
    defaults = {
        "typing_speed_kpm": 60.0, "backspace_freq": 0.03,
        "idle_time_sec": 30.0, "app_switch_count": 3,
        "session_duration_min": 30.0, "dwell_time_mean": 250.0,
        "flight_time_std": 120.0, "error_rate": 0.03,
        "mouse_velocity_var": 1.2,
    }
    clean: dict[str, float] = {}
    for key in FEATURE_NAMES:
        try:
            value = float(features.get(key, defaults[key]))
        except (TypeError, ValueError):
            value = defaults[key]
        if not (value == value and abs(value) != float("inf")):
            value = defaults[key]
        clean[key] = value
    return clean


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
def status() -> dict[str, Any]:
    with _ml_lock:
        loaded, error = _ml_engine is not None, _ml_error
    return {"status": "ok", "version": APP_VERSION, "model_ready": loaded,
            "model_error": error}


@app.get("/api/companies")
def companies() -> list[dict[str, Any]]:
    return db.get_all_companies()


@app.post("/api/login")
def login(payload: LoginPayload, request: Request, response: Response) -> dict[str, Any]:
    role = payload.role.strip().lower()
    if role == "admin":
        if not all((payload.username.strip(), payload.password, payload.company_name.strip())):
            raise HTTPException(400, "Enter your company, username, and password.")
        user = db.login_admin(payload.username.strip(), payload.password, payload.company_name.strip())
    elif role == "employee":
        if not all((payload.username.strip(), payload.password)):
            raise HTTPException(400, "Enter your username and password.")
        user = db.login_employee_by_invite(payload.username.strip(), payload.password)
    else:
        raise HTTPException(400, "Choose Employee or Admin sign in.")
    if not user:
        raise HTTPException(401, "Invalid username, password, or company.")
    return {"user": _issue_session(response, request, user)}


@app.post("/api/register/employee")
def register_employee(payload: EmployeeRegistration, request: Request, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(400, "Passwords do not match.")
    ok, message = db.register_employee(
        payload.username.strip(), payload.display_name.strip(), payload.password,
        payload.invite_key.strip()
    )
    if not ok:
        raise HTTPException(400, message)
    user = db.login_employee_by_invite(payload.username.strip(), payload.password)
    if not user:
        raise HTTPException(500, "Account created, but automatic sign in failed. Please sign in.")
    return {"message": message, "user": _issue_session(response, request, user)}


@app.post("/api/register/admin")
def register_admin(payload: AdminRegistration, request: Request, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(400, "Passwords do not match.")
    ok, message = db.register_admin(
        payload.username.strip(), payload.display_name.strip(), payload.password,
        payload.company_name.strip()
    )
    if not ok:
        raise HTTPException(400, message)
    user = db.login_admin(payload.username.strip(), payload.password, payload.company_name.strip())
    if not user:
        raise HTTPException(500, "Company created, but automatic sign in failed. Please sign in.")
    return {"message": message, "user": _issue_session(response, request, user)}


@app.post("/api/guest")
def guest(payload: GuestPayload, request: Request, response: Response) -> dict[str, Any]:
    display_name = payload.display_name.strip()
    if not display_name:
        raise HTTPException(400, "A display name is required.")
    return {"user": _issue_session(response, request, db.create_guest_session(display_name))}


@app.get("/api/me")
def me(request: Request) -> dict[str, Any]:
    return {"user": _current_user(request)}


@app.post("/api/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with _sessions_lock:
            _sessions.pop(token, None)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"success": True}


@app.get("/api/dashboard")
def dashboard(request: Request) -> dict[str, Any]:
    user = _current_user(request)
    if user.get("role") == "admin":
        raise HTTPException(403, "Use the company dashboard for admin accounts.")
    latest = db.get_latest_risk(user["id"])
    history = [_parse_record(r) for r in db.get_risk_history(user["id"], days=7)]
    alerts = db.get_alerts(user["id"])
    return {
        "latest": _parse_record(latest) if latest else None,
        "history": history, "alerts": alerts,
    }


@app.post("/api/monitoring/predict")
def predict(payload: MonitoringPayload, request: Request) -> dict[str, Any]:
    user = _current_user(request)
    if user.get("role") == "admin":
        raise HTTPException(403, "Admin accounts do not have an employee monitoring dashboard.")
    features = _feature_payload(payload.features)
    score, level = _model().predict_risk(features)
    db.save_risk_record(user["id"], score, features)
    db.save_behavioral_session(user["id"], features,
                               features.get("session_duration_min", 0.0))
    return {"risk_score": score, "risk_level": level, "features": features,
            "recorded_at": datetime.now().isoformat()}


@app.get("/api/alerts")
def alerts(request: Request) -> list[dict[str, Any]]:
    user = _current_user(request)
    return db.get_alerts(user["id"])


@app.post("/api/alerts/read")
def mark_alerts_read(request: Request) -> dict[str, bool]:
    user = _current_user(request)
    db.mark_alerts_read(user["id"])
    return {"success": True}


@app.get("/api/admin/summary")
def admin_summary(request: Request) -> dict[str, Any]:
    user = _admin(request)
    return db.get_company_risk_summary(user["company_id"])


@app.get("/api/admin/employees")
def admin_employees(request: Request) -> list[dict[str, Any]]:
    user = _admin(request)
    return db.get_company_employees(user["company_id"])


@app.get("/api/admin/employees/{employee_id}/history")
def employee_history(employee_id: int, request: Request) -> list[dict[str, Any]]:
    user = _admin(request)
    employees = db.get_company_employees(user["company_id"])
    if not any(e["id"] == employee_id for e in employees):
        raise HTTPException(404, "Employee not found in this company.")
    return [_parse_record(r) for r in db.get_risk_history(employee_id, days=7)]


@app.post("/api/admin/invites")
def invite(request: Request) -> dict[str, Any]:
    user = _admin(request)
    return {"invite_key": db.generate_invite_key(user["company_id"], user["id"]),
            "expires_in_days": 7}


@app.get("/api/export.csv")
def export_csv(request: Request) -> StreamingResponse:
    user = _current_user(request)
    records = db.get_risk_history(user["id"], days=30)
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["Date", "Risk Score", "Risk Level", "Typing kpm", "Backspace %",
                     "Idle (s)", "App Switches", "Duration (min)"])
    for record in records:
        features = _parse_record(record).get("features") or {}
        writer.writerow([record.get("recorded_at"), f"{float(record.get('risk_score', 0)):.1f}",
                         record.get("risk_level"), features.get("typing_speed_kpm", ""),
                         f"{float(features.get('backspace_freq', 0)) * 100:.1f}",
                         features.get("idle_time_sec", ""), features.get("app_switch_count", ""),
                         features.get("session_duration_min", "")])
    data = io.BytesIO(out.getvalue().encode("utf-8-sig"))
    return StreamingResponse(data, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={_export_filename(user, 'csv')}"})


@app.get("/api/export.html", response_class=HTMLResponse)
def export_html(request: Request) -> HTMLResponse:
    user = _current_user(request)
    records = db.get_risk_history(user["id"], days=30)
    latest = db.get_latest_risk(user["id"])
    display = user.get("display_name") or user.get("username") or "User"
    rows = "".join(
        "<tr><td>{}</td><td style='color:{};font-weight:700'>{:.1f}%</td><td>{}</td></tr>".format(
            esc(str(r.get("recorded_at", ""))[:16]),
            "#10B981" if r["risk_score"] < 30 else "#F59E0B" if r["risk_score"] < 60 else "#EF4444",
            float(r.get("risk_score", 0)), esc(str(r.get("risk_level", "unknown")).upper()))
        for r in records
    ) or '<tr><td colspan="3">No risk records for this period.</td></tr>'
    score = float(latest["risk_score"]) if latest else 0
    level = esc(str(latest["risk_level"]).upper()) if latest else "N/A"
    safe_display = (display.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>BurnoutShield report</title>
<style>body{{font:16px Arial,sans-serif;max-width:900px;margin:40px auto;color:#172033}}table{{width:100%;border-collapse:collapse}}th,td{{padding:10px;border-bottom:1px solid #ddd;text-align:left}}th{{background:#f3f4f6}}</style></head>
<body><h1>🛡️ BurnoutShield — Burnout Report</h1><p><b>Employee:</b> {safe_display} &nbsp;|&nbsp;
<b>Generated:</b> {datetime.now():%Y-%m-%d %H:%M} &nbsp;|&nbsp; <b>Current Risk:</b> {score:.1f}% ({level})</p>
<h2>30-DAY RISK HISTORY</h2>
<table><thead><tr><th>Recorded at</th><th>Risk score</th><th>Level</th></tr></thead><tbody>{rows}</tbody></table>
<footer>Generated by BurnoutShield v{APP_VERSION}<br>Behavioral measurements in the web version are collected only while monitoring is running in this browser tab.</footer></body></html>"""
    return HTMLResponse(html, headers={"Content-Disposition": f"attachment; filename={_export_filename(user, 'html')}"})
