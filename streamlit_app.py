"""
BurnoutShield — Streamlit Web Application
Hostable on Streamlit Community Cloud, Hugging Face Spaces, Render, or any VPS.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import pickle
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st

# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("burnoutshield.streamlit")

# Ensure app-relative paths work regardless of where streamlit is launched
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = str(BASE_DIR / "burnout.db")
DB_PATH = os.environ.get("BURNOUT_DB_PATH", DEFAULT_DB_PATH)

# Set DB_PATH on config module so database.py writes to the deployment directory
import config
config.DB_PATH = DB_PATH
import database as db
from ml_engine import FEATURE_NAMES, BurnoutMLEngine

# Set Streamlit Page Configuration
st.set_page_config(
    page_title="BurnoutShield · AI Workplace Wellbeing",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Custom CSS for modern dark UI matching BurnoutShield aesthetic ─────────────
st.markdown(
    """
    <style>
    /* Global theme overrides */
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #070A12 !important;
        color: #EEF2FF !important;
    }

    header[data-testid="stHeader"] {
        background-color: rgba(7, 10, 18, 0.85) !important;
        backdrop-filter: blur(8px);
    }

    section[data-testid="stSidebar"] {
        background-color: #0D1322 !important;
        border-right: 1px solid #1E2D47;
    }

    /* Metrics and cards styling */
    div[data-testid="stMetric"] {
        background: #111827 !important;
        border: 1px solid #1E2D47 !important;
        padding: 16px 20px;
        border-radius: 12px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    }

    div[data-testid="stMetricLabel"] p {
        color: #94A3B8 !important;
        font-weight: 500;
        font-size: 0.85rem;
    }

    div[data-testid="stMetricValue"] div {
        color: #EEF2FF !important;
        font-weight: 700;
    }

    /* Forms, expanders, and tabs */
    div[data-testid="stForm"], div[data-testid="stExpander"] {
        background: #111827 !important;
        border: 1px solid #1E2D47 !important;
        border-radius: 12px;
    }

    button[data-baseweb="tab"] {
        color: #94A3B8 !important;
        font-weight: 600;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #EEF2FF !important;
    }

    /* Custom cards */
    .dashboard-card {
        background: #111827;
        border: 1px solid #1E2D47;
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
        box-shadow: 0 4px 14px rgba(0,0,0,0.25);
    }

    .risk-badge {
        display: inline-block;
        padding: 6px 14px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
        letter-spacing: 0.5px;
    }
    .badge-low { background: #062817; color: #10B981; border: 1px solid #10B98155; }
    .badge-medium { background: #291c04; color: #F59E0B; border: 1px solid #F59E0B55; }
    .badge-high { background: #2e0909; color: #EF4444; border: 1px solid #EF444455; }
    .badge-critical { background: #380718; color: #F43F5E; border: 1px solid #F43F5E55; }

    /* Button accents */
    div.stButton > button:first-child {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    </style>
    """,
    unsafe_allow_html=True
)


# ── Cached ML Model & DB Initialization ────────────────────────────────────────

@st.cache_resource(show_spinner="Initializing database & loading AI model...")
def initialize_system():
    # Make sure parent directory exists
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db.init_db()

    model_path = BASE_DIR / "ml_model.pkl"
    if not model_path.is_file():
        raise FileNotFoundError(f"Trained model not found at {model_path}")

    with open(model_path, "rb") as f:
        model = pickle.load(f)

    engine = BurnoutMLEngine.__new__(BurnoutMLEngine)
    engine.model_path = str(model_path)
    engine.model = model
    return engine

try:
    ml_engine = initialize_system()
except Exception as exc:
    st.error(f"⚠️ Initialization Error: {exc}")
    st.stop()


# ── Session State Management ───────────────────────────────────────────────────

if "user" not in st.session_state:
    st.session_state.user = None
if "auth_mode" not in st.session_state:
    st.session_state.auth_mode = "Employee"


def get_risk_theme(score: float) -> Tuple[str, str, str]:
    """Return (label, badge_class, color_hex)."""
    if score < 30:
        return "Low", "badge-low", "#10B981"
    elif score < 60:
        return "Moderate", "badge-medium", "#F59E0B"
    elif score < 80:
        return "High", "badge-high", "#EF4444"
    else:
        return "Critical", "badge-critical", "#F43F5E"


def parse_record(rec: dict) -> dict:
    d = dict(rec)
    raw = d.get("features")
    if isinstance(raw, str):
        try:
            d["features"] = json.loads(raw)
        except Exception:
            d["features"] = {}
    elif not isinstance(raw, dict):
        d["features"] = {}
    return d


# ── Authentication Views ───────────────────────────────────────────────────────

def show_auth_page():
    col1, col2 = st.columns([1, 1], gap="large")

    with col1:
        st.markdown(
            """
            <div style="padding: 30px 10px;">
                <h1 style="font-size: 2.8rem; margin-bottom: 0.2rem; color: #8B5CF6;">◈ BurnoutShield</h1>
                <p style="font-size: 1.15rem; color: #94A3B8; margin-bottom: 2rem;">
                    Behavioral AI for Workplace Wellbeing & Emotional Health
                </p>
                <div style="background: #111827; border: 1px solid #1E2D47; border-radius: 12px; padding: 20px; margin-bottom: 20px;">
                    <h4 style="color: #06B6D4; margin-top: 0;">🔒 Private by Design</h4>
                    <p style="color: #94A3B8; font-size: 0.95rem; line-height: 1.5; margin: 0;">
                        BurnoutShield evaluates high-level behavioral dynamics (keystroke rhythm, task pacing, and error bursts) without ever capturing keystroke text, private credentials, or content.
                    </p>
                </div>
                <div style="background: #111827; border: 1px solid #1E2D47; border-radius: 12px; padding: 18px;">
                    <p style="color: #94A3B8; font-size: 0.9rem; margin: 0;">
                        <b>Quick Demo Credentials:</b><br>
                        • <b>Employee:</b> Username <code>alice</code> | Password <code>emp123</code><br>
                        • <b>Admin:</b> Company <code>DemoCorp</code> | Username <code>admin</code> | Password <code>admin123</code><br>
                        • <b>Personal / Guest:</b> No password required (instant session)
                    </p>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col2:
        st.markdown("### Access Portal")
        auth_tab = st.radio(
            "Account Type",
            ["Employee Sign In", "Company Admin Sign In", "Personal Guest", "Register (Employee)", "Register (Company)"],
            horizontal=False
        )

        st.divider()

        if auth_tab == "Employee Sign In":
            with st.form("emp_login_form"):
                uname = st.text_input("Username", value="alice")
                pwd = st.text_input("Password", type="password", value="emp123")
                submitted = st.form_submit_button("Sign In as Employee", use_container_width=True)
                if submitted:
                    if not uname.strip() or not pwd:
                        st.error("Please provide both username and password.")
                    else:
                        user = db.login_employee_by_invite(uname.strip(), pwd)
                        if user:
                            st.session_state.user = dict(user)
                            st.success("Signed in successfully!")
                            st.rerun()
                        else:
                            st.error("Invalid credentials. Please verify your username and password.")

        elif auth_tab == "Company Admin Sign In":
            companies = db.get_all_companies()
            comp_names = [c["name"] for c in companies] if companies else ["DemoCorp"]
            with st.form("admin_login_form"):
                comp = st.selectbox("Company", comp_names)
                uname = st.text_input("Admin Username", value="admin")
                pwd = st.text_input("Admin Password", type="password", value="admin123")
                submitted = st.form_submit_button("Sign In as Admin", use_container_width=True)
                if submitted:
                    if not uname.strip() or not pwd or not comp:
                        st.error("All fields are required.")
                    else:
                        user = db.login_admin(uname.strip(), pwd, comp)
                        if user:
                            st.session_state.user = dict(user)
                            st.success("Admin authenticated!")
                            st.rerun()
                        else:
                            st.error("Invalid admin credentials or company name.")

        elif auth_tab == "Personal Guest":
            with st.form("guest_login_form"):
                display_name = st.text_input("Your Display Name", value="Alex Rivera")
                submitted = st.form_submit_button("Start Guest Session", use_container_width=True)
                if submitted:
                    if not display_name.strip():
                        st.error("Please enter a display name.")
                    else:
                        user = db.create_guest_session(display_name.strip())
                        st.session_state.user = dict(user)
                        st.success("Guest session active!")
                        st.rerun()

        elif auth_tab == "Register (Employee)":
            with st.form("emp_register_form"):
                st.caption("Join an existing company workspace using an invite key provided by your admin.")
                display_name = st.text_input("Full Display Name")
                uname = st.text_input("Preferred Username")
                invite_key = st.text_input("Company Invite Key", help="7-day single-use key")
                pwd = st.text_input("Password (min 8 chars)", type="password")
                pwd_conf = st.text_input("Confirm Password", type="password")
                submitted = st.form_submit_button("Create Employee Account", use_container_width=True)
                if submitted:
                    if pwd != pwd_conf:
                        st.error("Passwords do not match.")
                    elif len(pwd) < 8:
                        st.error("Password must be at least 8 characters.")
                    else:
                        ok, msg = db.register_employee(uname.strip(), display_name.strip(), pwd, invite_key.strip())
                        if ok:
                            user = db.login_employee_by_invite(uname.strip(), pwd)
                            st.session_state.user = dict(user)
                            st.success(f"{msg} Signed in automatically.")
                            st.rerun()
                        else:
                            st.error(msg)

        elif auth_tab == "Register (Company)":
            with st.form("comp_register_form"):
                st.caption("Create a new organizational workspace and admin manager account.")
                company_name = st.text_input("Company / Organization Name")
                display_name = st.text_input("Administrator Name")
                uname = st.text_input("Admin Username")
                pwd = st.text_input("Admin Password (min 8 chars)", type="password")
                pwd_conf = st.text_input("Confirm Password", type="password")
                submitted = st.form_submit_button("Register Company & Admin", use_container_width=True)
                if submitted:
                    if pwd != pwd_conf:
                        st.error("Passwords do not match.")
                    elif len(pwd) < 8:
                        st.error("Password must be at least 8 characters.")
                    else:
                        ok, msg = db.register_admin(uname.strip(), display_name.strip(), pwd, company_name.strip())
                        if ok:
                            user = db.login_admin(uname.strip(), pwd, company_name.strip())
                            st.session_state.user = dict(user)
                            st.success(f"{msg} Welcome!")
                            st.rerun()
                        else:
                            st.error(msg)


# ── Employee / Personal Dashboard ──────────────────────────────────────────────

def show_employee_dashboard(user: dict):
    user_id = user["id"]
    display_name = user.get("display_name") or user.get("username") or "User"
    company_name = user.get("company_name") or "Personal Workspace"

    # Header section
    head_col1, head_col2 = st.columns([3, 1])
    with head_col1:
        st.title(f"Welcome back, {display_name}")
        st.caption(f"🛡️ {company_name} · Emotional Burnout & Pacing Analysis")
    with head_col2:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🚪 Sign Out", use_container_width=True):
            st.session_state.user = None
            st.rerun()

    st.divider()

    # Tabs for Workflow
    tab_overview, tab_monitor, tab_history, tab_alerts = st.tabs(
        ["📊 Overview & Metrics", "🎯 Run Behavioral Assessment", "📈 7-Day Trend & History", "🔔 Alerts & Insights"]
    )

    latest_raw = db.get_latest_risk(user_id)
    latest = parse_record(latest_raw) if latest_raw else None
    current_score = float(latest["risk_score"]) if latest else 0.0
    label, badge_cls, color_hex = get_risk_theme(current_score)
    features = latest.get("features", {}) if latest else {}

    # TAB 1: OVERVIEW & METRICS
    with tab_overview:
        col_gauge, col_signals = st.columns([1, 2], gap="medium")

        with col_gauge:
            st.markdown(
                f"""
                <div class="dashboard-card" style="text-align: center; padding: 35px 20px;">
                    <p style="color: #94A3B8; font-size: 0.85rem; letter-spacing: 1px; margin-bottom: 8px;">CURRENT BURNOUT RISK</p>
                    <h1 style="font-size: 3.8rem; margin: 0; color: {color_hex}; font-weight: 800;">{current_score:.1f}%</h1>
                    <div style="margin-top: 12px;">
                        <span class="risk-badge {badge_cls}">{label.upper()} LEVEL</span>
                    </div>
                    <p style="color: #64748B; font-size: 0.8rem; margin-top: 15px;">
                        {f"Last updated: {str(latest['recorded_at'])[:16]}" if latest else "No assessments yet."}
                    </p>
                </div>
                """,
                unsafe_allow_html=True
            )

        with col_signals:
            st.markdown("#### Primary Behavioral Signals")
            m1, m2, m3 = st.columns(3)
            m1.metric("Typing Speed", f"{features.get('typing_speed_kpm', 65.0):.1f} kpm")
            m2.metric("Backspace Rate", f"{features.get('backspace_freq', 0.02) * 100:.1f} %")
            m3.metric("Idle Time", f"{features.get('idle_time_sec', 15.0):.0f} sec")

            m4, m5, m6 = st.columns(3)
            m4.metric("Activity Gaps", f"{int(features.get('app_switch_count', 2))}")
            m5.metric("Session Duration", f"{features.get('session_duration_min', 45.0):.0f} min")
            m6.metric("Error Rate", f"{features.get('error_rate', 0.01) * 100:.1f} %")

    # TAB 2: BEHAVIORAL ASSESSMENT SIMULATION
    with tab_monitor:
        st.markdown("### Run a Behavioral Assessment")
        st.caption("Adjust the sliders below to simulate or input recent typing rhythm, pause frequency, and cognitive load indicators.")

        with st.form("assessment_form"):
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                speed = st.slider("Typing Speed (keystrokes / min)", min_value=10.0, max_value=120.0, value=float(features.get("typing_speed_kpm", 65.0)), step=1.0)
                backspace = st.slider("Backspace Frequency (%)", min_value=0.0, max_value=40.0, value=float(features.get("backspace_freq", 0.03)) * 100, step=0.5) / 100.0
                idle = st.slider("Idle Time (seconds)", min_value=0.0, max_value=300.0, value=float(features.get("idle_time_sec", 20.0)), step=5.0)

            with col_b:
                switches = st.number_input("Activity / Context Gaps (events)", min_value=0, max_value=50, value=int(features.get("app_switch_count", 3)))
                duration = st.slider("Session Duration (minutes)", min_value=5.0, max_value=300.0, value=float(features.get("session_duration_min", 45.0)), step=5.0)
                dwell = st.slider("Mean Key Dwell Time (ms)", min_value=100.0, max_value=700.0, value=float(features.get("dwell_time_mean", 230.0)), step=10.0)

            with col_c:
                flight = st.slider("Flight Time Std Dev (ms)", min_value=50.0, max_value=500.0, value=float(features.get("flight_time_std", 95.0)), step=10.0)
                error = st.slider("Typing Error Rate (%)", min_value=0.0, max_value=40.0, value=float(features.get("error_rate", 0.02)) * 100, step=0.5) / 100.0
                mouse = st.slider("Mouse Movement Velocity Variance", min_value=0.1, max_value=5.0, value=float(features.get("mouse_velocity_var", 1.0)), step=0.1)

            submit_assessment = st.form_submit_button("⚡ Evaluate Burnout Risk with ML Model", use_container_width=True)

            if submit_assessment:
                input_features = {
                    "typing_speed_kpm": speed,
                    "backspace_freq": backspace,
                    "idle_time_sec": idle,
                    "app_switch_count": switches,
                    "session_duration_min": duration,
                    "dwell_time_mean": dwell,
                    "flight_time_std": flight,
                    "error_rate": error,
                    "mouse_velocity_var": mouse,
                }
                score, lvl = ml_engine.predict_risk(input_features)
                db.save_risk_record(user_id, score, input_features)
                db.save_behavioral_session(user_id, input_features, duration)

                lbl, b_cls, c_hex = get_risk_theme(score)
                st.success(f"Assessment completed: Risk Score is **{score:.1f}%** ({lbl} Level)")
                st.rerun()

    # TAB 3: TREND & HISTORY
    with tab_history:
        st.markdown("### 7-Day Burnout Risk Trend")
        history_records = [parse_record(r) for r in db.get_risk_history(user_id, days=7)]

        if history_records:
            chart_df = pd.DataFrame([
                {
                    "Timestamp": str(r["recorded_at"])[:16],
                    "Burnout Risk (%)": float(r["risk_score"]),
                    "Risk Level": r["risk_level"].upper()
                }
                for r in history_records
            ])
            st.line_chart(chart_df.set_index("Timestamp")["Burnout Risk (%)"])
            st.dataframe(chart_df, use_container_width=True)
        else:
            st.info("No assessment records found for this period.")

        st.divider()
        st.markdown("#### Export Report")
        col_csv, col_html = st.columns(2)
        with col_csv:
            # Generate CSV in-memory
            csv_buf = io.StringIO()
            writer = csv.writer(csv_buf)
            writer.writerow(["Date", "Risk Score", "Risk Level", "Typing kpm", "Backspace %", "Idle (s)", "App Switches", "Duration (min)"])
            all_records = db.get_risk_history(user_id, days=30)
            for r in all_records:
                feat = parse_record(r).get("features", {})
                writer.writerow([
                    r.get("recorded_at"),
                    f"{float(r.get('risk_score', 0)):.1f}",
                    r.get("risk_level"),
                    feat.get("typing_speed_kpm", ""),
                    f"{float(feat.get('backspace_freq', 0)) * 100:.1f}",
                    feat.get("idle_time_sec", ""),
                    feat.get("app_switch_count", ""),
                    feat.get("session_duration_min", "")
                ])
            st.download_button(
                "📥 Download CSV Data (30 Days)",
                data=csv_buf.getvalue(),
                file_name=f"burnout_report_{user.get('username', 'user')}.csv",
                mime="text/csv",
                use_container_width=True
            )

        with col_html:
            # HTML Report Download
            html_rows = "".join(
                f"<tr><td>{str(r.get('recorded_at', ''))[:16]}</td><td style='font-weight:700'>{float(r.get('risk_score', 0)):.1f}%</td><td>{str(r.get('risk_level', 'unknown')).upper()}</td></tr>"
                for r in all_records
            ) or '<tr><td colspan="3">No risk records found.</td></tr>'
            html_content = f"""<!doctype html><html><head><meta charset="utf-8"><title>BurnoutShield Report</title>
            <style>body{{font-family:Arial,sans-serif;max-width:800px;margin:30px auto;color:#1e293b}}table{{width:100%;border-collapse:collapse;margin-top:20px}}th,td{{padding:10px;border-bottom:1px solid #cbd5e1;text-align:left}}th{{background:#f1f5f9}}</style>
            </head><body>
            <h1>🛡️ BurnoutShield — Burnout Risk Report</h1>
            <p><b>User:</b> {display_name} &nbsp;|&nbsp; <b>Date:</b> {datetime.now():%Y-%m-%d %H:%M} &nbsp;|&nbsp; <b>Current Score:</b> {current_score:.1f}%</p>
            <table><thead><tr><th>Date</th><th>Risk Score</th><th>Level</th></tr></thead><tbody>{html_rows}</tbody></table>
            </body></html>"""
            st.download_button(
                "📄 Download Printable HTML Summary",
                data=html_content,
                file_name=f"burnout_summary_{user.get('username', 'user')}.html",
                mime="text/html",
                use_container_width=True
            )

    # TAB 4: ALERTS & RECOMMENDATIONS
    with tab_alerts:
        st.markdown("### System Alerts & Notifications")
        user_alerts = db.get_alerts(user_id)
        if user_alerts:
            for alert in user_alerts:
                st.warning(f"**{alert.get('message')}** (Recorded at {str(alert.get('created_at'))[:16]})")
            if st.button("Mark All Alerts as Read"):
                db.mark_alerts_read(user_id)
                st.success("Alerts marked as read.")
                st.rerun()
        else:
            st.success("✨ All caught up! No active wellbeing alerts.")


# ── Company Admin Dashboard ───────────────────────────────────────────────────

def show_admin_dashboard(user: dict):
    comp_id = user["company_id"]
    comp_name = user.get("company_name") or "Company Workspace"
    admin_name = user.get("display_name") or user.get("username") or "Admin"

    head_col1, head_col2 = st.columns([3, 1])
    with head_col1:
        st.title(f"{comp_name} — Admin Dashboard")
        st.caption(f"🛡️ Logged in as Administrator: {admin_name}")
    with head_col2:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🚪 Sign Out", use_container_width=True):
            st.session_state.user = None
            st.rerun()

    st.divider()

    # Overview Metrics
    summary = db.get_company_risk_summary(comp_id)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Team Members", f"{summary.get('total', 0)}")
    c2.metric("Company Avg Risk", f"{summary.get('avg_risk', 0):.1f}%")
    c3.metric("Elevated Risk", f"{summary.get('high_risk', 0)}")
    c4.metric("Healthy / Low Risk", f"{summary.get('low_risk', 0)}")

    st.markdown("<br>", unsafe_allow_html=True)

    tab_team, tab_invites = st.tabs(["👥 Team Overview & Health History", "🔑 Employee Invites"])

    with tab_team:
        employees = db.get_company_employees(comp_id)
        if employees:
            emp_data = []
            for emp in employees:
                score = emp.get("risk_score")
                score_str = f"{float(score):.1f}%" if score is not None else "N/A"
                emp_data.append({
                    "ID": emp["id"],
                    "Employee Name": emp.get("display_name") or emp["username"],
                    "Username": emp["username"],
                    "Risk Level": (emp.get("risk_level") or "Unknown").upper(),
                    "Latest Risk Score": score_str,
                    "Last Active": str(emp.get("last_login") or "Never")[:16],
                })

            st.dataframe(pd.DataFrame(emp_data), use_container_width=True)

            st.divider()
            st.markdown("#### Inspect Individual Employee Trend")
            emp_map = {f"{e.get('display_name') or e['username']} (@{e['username']})": e["id"] for e in employees}
            selected_emp_name = st.selectbox("Select Team Member", list(emp_map.keys()))
            selected_id = emp_map[selected_emp_name]

            emp_records = [parse_record(r) for r in db.get_risk_history(selected_id, days=7)]
            if emp_records:
                trend_df = pd.DataFrame([
                    {
                        "Timestamp": str(r["recorded_at"])[:16],
                        "Burnout Risk (%)": float(r["risk_score"]),
                        "Level": r["risk_level"].upper()
                    }
                    for r in emp_records
                ])
                st.line_chart(trend_df.set_index("Timestamp")["Burnout Risk (%)"])
                st.caption(f"Showing last {len(emp_records)} measurements for {selected_emp_name}")
            else:
                st.info(f"No risk history logged yet for {selected_emp_name}.")
        else:
            st.info("No employees registered yet. Generate an invite key to onboard team members.")

    with tab_invites:
        st.markdown("### Generate Employee Registration Keys")
        st.caption("Invite keys expire after 7 days and are strictly single-use.")
        if st.button("➕ Generate New Invite Key", type="primary"):
            key = db.generate_invite_key(comp_id, user["id"])
            st.success(f"**Generated Invite Key:** `{key}`")
            st.code(key, language="text")
            st.info("Share this key with your employee to let them register under your organization.")


# ── Main Entry Router ─────────────────────────────────────────────────────────

def main():
    user = st.session_state.user
    if not user:
        show_auth_page()
    else:
        role = user.get("role")
        if role == "admin":
            show_admin_dashboard(user)
        else:
            show_employee_dashboard(user)


if __name__ == "__main__":
    main()
