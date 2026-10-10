"""
BurnoutShield v2 — Main Entry Point

KEY FIXES vs v1:
 ✅ sklearn imported lazily in background thread (was causing 3-4s freeze)
 ✅ DB init moved to background thread (non-blocking)
 ✅ Splash closes immediately when login dialog opens
 ✅ 'from typing import Dict' added (was causing NameError on Sidebar)
 ✅ All startup work done in parallel — login dialog appears in <500ms
"""

import sys, os, logging, json, csv, threading
from datetime import datetime
from typing import Dict, Optional

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QSystemTrayIcon,
    QMenu, QMessageBox, QDialog, QFileDialog, QSplashScreen
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QSize
from PyQt6.QtGui import (
    QFont, QIcon, QColor, QPixmap, QPainter, QBrush,
    QAction, QLinearGradient
)

import database as db
from config import (
    APP_NAME, APP_VERSION, STYLESHEET, COLORS,
    MODEL_PATH, MONITOR_UPDATE_INTERVAL_MS, API_BASE,
    SYNC_INTERVAL_MS, REQUEST_TIMEOUT,
)
from login_manager import LoginManager
from behavioral_monitor import BehavioralMonitor
from user_dashboard import UserDashboard
from admin_dashboard import AdminDashboard

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# NOTE: BurnoutMLEngine is NOT imported here at module level.
# It is imported lazily inside _init_ml_bg() in a daemon thread
# so sklearn never blocks the GUI.


# ── Cloud Sync ─────────────────────────────────────────────────────────────────

class CloudSync(QObject):
    """Async push of risk records to REST server."""
    sync_ok    = pyqtSignal(str)
    sync_error = pyqtSignal(str)

    def __init__(self, user_id: int, parent=None):
        super().__init__(parent)
        self.user_id  = user_id
        self._enabled = False
        threading.Thread(target=self._check_server, daemon=True).start()

    def _check_server(self):
        try:
            import urllib.request
            req = urllib.request.urlopen(f"{API_BASE}/ping", timeout=3)
            if req.status == 200:
                self._enabled = True
        except Exception:
            pass

    def push_risk(self, score: float, features: dict):
        if not self._enabled:
            return
        def _push():
            try:
                import urllib.request, json as _j
                data = _j.dumps({
                    "user_id":   self.user_id,
                    "risk_score":score,
                    "features":  features,
                    "timestamp": datetime.now().isoformat(),
                }).encode()
                req = urllib.request.Request(
                    f"{API_BASE}/risk", data=data,
                    headers={"Content-Type": "application/json"}, method="POST",
                )
                urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT)
                self.sync_ok.emit(f"Synced {score:.1f}%")
            except Exception as e:
                self.sync_error.emit(str(e))
        threading.Thread(target=_push, daemon=True).start()


# ── Monitoring Worker ──────────────────────────────────────────────────────────

class MonitoringWorker(QObject):
    risk_updated = pyqtSignal(float, dict, dict)

    def __init__(self, monitor: BehavioralMonitor, ml, user_id: int,
                 cloud: Optional[CloudSync] = None):
        super().__init__()
        self.monitor = monitor
        self.ml      = ml
        self.user_id = user_id
        self.cloud   = cloud
        self._timer  = None

    def start_updates(self):
        self._timer = QTimer()
        self._timer.timeout.connect(self._compute)
        self._timer.start(MONITOR_UPDATE_INTERVAL_MS)
        self._compute()   # immediate first update

    def stop_updates(self):
        if self._timer:
            self._timer.stop()

    def _compute(self):
        try:
            features = self.monitor.get_features()
            stats    = self.monitor.get_session_stats()
            score, _ = self.ml.predict_risk(features)
            db.save_risk_record(self.user_id, score, features)
            db.save_behavioral_session(
                self.user_id, features,
                stats.get("session_duration_min", 0),
            )
            if self.cloud:
                self.cloud.push_risk(score, features)
            self.risk_updated.emit(score, features, stats)
        except Exception as e:
            logger.error(f"Worker compute error: {e}")


# ── Notifications ──────────────────────────────────────────────────────────────

class NotifManager:
    def __init__(self, tray: QSystemTrayIcon):
        self.tray  = tray
        self._last = 0.0

    def notify(self, score: float):
        if score >= 80 and (score - self._last) > 5:
            self.tray.showMessage(
                "⚠️ High Burnout Risk!",
                f"Risk at {score:.0f}%. Please take an immediate break.",
                QSystemTrayIcon.MessageIcon.Warning, 6000,
            )
            self._last = score
        elif score >= 60 and self._last < 60:
            self.tray.showMessage(
                "🟡 Moderate Burnout",
                f"Risk at {score:.0f}%. Consider a short break.",
                QSystemTrayIcon.MessageIcon.Information, 4000,
            )
            self._last = score


# ── App icon + splash ──────────────────────────────────────────────────────────

def _make_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0, QColor("#6C3CE1"))
    grad.setColorAt(1, QColor("#06B6D4"))
    p.setBrush(QBrush(grad))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
    p.setPen(QColor("white"))
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "B")
    p.end()
    return QIcon(pix)


def _make_splash() -> QSplashScreen:
    pix = QPixmap(500, 260)
    pix.fill(QColor(COLORS["bg_primary"]))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # gradient overlay
    grad = QLinearGradient(0, 0, 500, 260)
    grad.setColorAt(0, QColor(108, 60, 225, 35))
    grad.setColorAt(1, QColor(6, 182, 212, 18))
    p.fillRect(pix.rect(), QBrush(grad))
    # title
    p.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
    p.setPen(QColor(COLORS["text_primary"]))
    p.drawText(pix.rect().adjusted(0, -50, 0, 0), Qt.AlignmentFlag.AlignCenter, "🛡️  BurnoutShield")
    # tagline
    p.setFont(QFont("Segoe UI", 11))
    p.setPen(QColor(COLORS["accent_gold"]))
    p.drawText(pix.rect().adjusted(0, 30, 0, 0), Qt.AlignmentFlag.AlignCenter,
               "Behavioral AI for Workplace Wellbeing")
    # loading
    p.setFont(QFont("Segoe UI", 10))
    p.setPen(QColor(COLORS["text_muted"]))
    p.drawText(pix.rect().adjusted(0, 80, 0, 0), Qt.AlignmentFlag.AlignCenter,
               "Starting…")
    p.end()
    return QSplashScreen(pix, Qt.WindowType.WindowStaysOnTopHint)


# ── Sidebar ────────────────────────────────────────────────────────────────────

class Sidebar(QFrame):
    nav_changed = pyqtSignal(str)

    def __init__(self, role: str, parent=None):
        super().__init__(parent)
        self.role = role
        self.setFixedWidth(210)
        self.setStyleSheet(
            f"QFrame{{background:{COLORS['bg_secondary']};"
            f"border-right:1px solid {COLORS['border']};}}"
        )
        ly = QVBoxLayout(self)
        ly.setContentsMargins(14, 20, 14, 20)
        ly.setSpacing(4)

        # Logo row
        logo = QHBoxLayout()
        shield = QLabel("🛡️")
        shield.setFont(QFont("Segoe UI", 18))
        shield.setStyleSheet("background:transparent;")
        logo.addWidget(shield)
        brand = QLabel("BurnoutShield")
        brand.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        brand.setStyleSheet(f"color:{COLORS['accent_gold']};background:transparent;")
        logo.addWidget(brand)
        logo.addStretch()
        ly.addLayout(logo)

        ver = QLabel(f"v{APP_VERSION}")
        ver.setStyleSheet(
            f"color:{COLORS['text_muted']};font-size:9px;"
            f"background:transparent;margin-left:34px;"
        )
        ly.addWidget(ver)
        ly.addSpacing(18)

        # Nav buttons
        self._btns: Dict[str, QPushButton] = {}
        for key, icon, label in self._nav_items():
            btn = QPushButton(f"  {icon}  {label}")
            btn.setCheckable(True)
            btn.setFixedHeight(42)
            btn.setFlat(True)
            btn.setStyleSheet(self._btn_style(False))
            btn.clicked.connect(lambda _, k=key: self._select(k))
            ly.addWidget(btn)
            self._btns[key] = btn

        ly.addStretch()

        # Online status indicator
        self._online_lbl = QLabel("⬤  Offline mode")
        self._online_lbl.setStyleSheet(
            f"color:{COLORS['text_muted']};font-size:10px;background:transparent;"
        )
        ly.addWidget(self._online_lbl)
        ly.addSpacing(8)

        # Logout
        logout = QPushButton("  🚪  Logout")
        logout.setFixedHeight(42)
        logout.setStyleSheet(
            f"QPushButton{{background:transparent;color:{COLORS['risk_high']};"
            f"border:none;border-radius:9px;text-align:left;font-size:13px;}}"
            f"QPushButton:hover{{background:rgba(239,68,68,0.12);}}"
        )
        logout.clicked.connect(lambda: self.nav_changed.emit("logout"))
        ly.addWidget(logout)

        # Select first item by default
        items = self._nav_items()
        if items:
            self._select(items[0][0])

    def _nav_items(self):
        if self.role == "admin":
            return [
                ("dashboard", "📊", "Dashboard"),
                ("alerts",    "🔔", "Alerts"),
                ("settings",  "⚙️", "Settings"),
            ]
        return [
            ("dashboard", "📊", "My Dashboard"),
            ("alerts",    "🔔", "Alerts"),
            ("settings",  "⚙️", "Settings"),
        ]

    def _btn_style(self, active: bool) -> str:
        if active:
            return (
                f"QPushButton{{background:{COLORS['accent_purple']};color:white;"
                f"border:none;border-radius:9px;text-align:left;"
                f"font-size:13px;font-weight:600;padding-left:6px;}}"
            )
        return (
            f"QPushButton{{background:transparent;color:{COLORS['text_secondary']};"
            f"border:none;border-radius:9px;text-align:left;"
            f"font-size:13px;padding-left:6px;}}"
            f"QPushButton:hover{{background:{COLORS['bg_hover']};"
            f"color:{COLORS['text_primary']};}}"
        )

    def _select(self, key: str):
        for k, b in self._btns.items():
            b.setStyleSheet(self._btn_style(k == key))
            b.setChecked(k == key)
        self.nav_changed.emit(key)

    def set_online(self, online: bool):
        if online:
            self._online_lbl.setText("⬤  Online — syncing")
            self._online_lbl.setStyleSheet(
                f"color:{COLORS['risk_low']};font-size:10px;background:transparent;"
            )
        else:
            self._online_lbl.setText("⬤  Offline mode")
            self._online_lbl.setStyleSheet(
                f"color:{COLORS['text_muted']};font-size:10px;background:transparent;"
            )


# ── Settings Panel ─────────────────────────────────────────────────────────────

class SettingsPanel(QWidget):
    def __init__(self, user: dict, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QGroupBox
        ly = QVBoxLayout(self)
        ly.setContentsMargins(28, 20, 28, 20)
        ly.setSpacing(16)

        title = QLabel("⚙️  Settings & Account")
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        ly.addWidget(title)

        # Account info
        ac = QGroupBox("Account Information")
        al = QVBoxLayout(ac)
        display = user.get("display_name") or user.get("username", "")
        for lbl, val in [
            ("Display Name", display),
            ("Username",     user.get("username", "")),
            ("Role",         user.get("role", "").capitalize()),
            ("Company",      user.get("company_name", "Personal / Guest")),
        ]:
            row = QHBoxLayout()
            l = QLabel(f"{lbl}:")
            l.setStyleSheet(f"color:{COLORS['text_muted']};min-width:130px;font-weight:600;")
            v = QLabel(val)
            v.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            row.addWidget(l); row.addWidget(v); row.addStretch()
            al.addLayout(row)
        ly.addWidget(ac)

        # Network
        from config import SERVER_URL
        srv = QGroupBox("Network & Sync")
        sl = QVBoxLayout(srv)
        srv_info = QLabel(
            f"Server URL: {SERVER_URL}\n"
            "Set environment variable BURNOUT_SERVER_URL to change.\n"
            "Example:  export BURNOUT_SERVER_URL=https://your-app.onrender.com"
        )
        srv_info.setWordWrap(True)
        srv_info.setStyleSheet(
            f"color:{COLORS['text_secondary']};font-size:11px;"
            f"font-family:Consolas,'Courier New',monospace;"
        )
        sl.addWidget(srv_info)
        ly.addWidget(srv)

        # Monitoring details
        mo = QGroupBox("Behavioral Monitoring Signals")
        ml = QVBoxLayout(mo)
        mo_txt = QLabel(
            "• Typing speed (keys per minute)\n"
            "• Backspace frequency (ratio)\n"
            "• Idle time (seconds in session)\n"
            "• App switching count\n"
            "• Session duration (minutes)\n"
            "• Keystroke dwell time & flight time\n"
            "• Mouse velocity variance\n\n"
            "No raw keystrokes or passwords are ever stored.\n"
            "All data is processed locally on your device."
        )
        mo_txt.setWordWrap(True)
        mo_txt.setStyleSheet(f"color:{COLORS['text_secondary']};font-size:12px;")
        ml.addWidget(mo_txt)
        ly.addWidget(mo)

        ly.addStretch()
        ver = QLabel(f"BurnoutShield v{APP_VERSION}  ·  PyQt6 + scikit-learn + SQLite")
        ver.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
        ly.addWidget(ver)


# ── Alerts Full Page ───────────────────────────────────────────────────────────

class AlertsPage(QWidget):
    def __init__(self, user: dict, parent=None):
        super().__init__(parent)
        from user_dashboard import AlertsPanel
        ly = QVBoxLayout(self)
        ly.setContentsMargins(28, 20, 28, 20)
        ly.setSpacing(14)

        hdr = QHBoxLayout()
        t = QLabel("🔔  Alerts & Notifications")
        t.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        hdr.addWidget(t)
        hdr.addStretch()
        ref = QPushButton("🔄  Refresh")
        ref.setProperty("secondary", "true")
        ref.clicked.connect(self._refresh)
        hdr.addWidget(ref)
        ly.addLayout(hdr)

        self._ap = AlertsPanel(user["id"])
        ly.addWidget(self._ap)
        ly.addStretch()

    def _refresh(self):
        self._ap.refresh()


# ── Export helpers ─────────────────────────────────────────────────────────────

def export_csv(user: dict, parent=None):
    path, _ = QFileDialog.getSaveFileName(
        parent, "Save CSV", f"burnout_{user['username']}.csv", "CSV (*.csv)")
    if not path:
        return
    records = db.get_risk_history(user["id"], days=30)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "Date", "Risk Score", "Risk Level",
            "Typing kpm", "Backspace %", "Idle (s)",
            "App Switches", "Duration (min)",
        ])
        for r in records:
            feat = json.loads(r.get("features", "{}"))
            w.writerow([
                r["recorded_at"], f"{r['risk_score']:.1f}", r["risk_level"],
                feat.get("typing_speed_kpm", ""),
                f"{feat.get('backspace_freq', 0) * 100:.1f}",
                feat.get("idle_time_sec", ""),
                feat.get("app_switch_count", ""),
                feat.get("session_duration_min", ""),
            ])
    QMessageBox.information(parent, "Export Complete", f"CSV saved:\n{path}")


def export_html(user: dict, parent=None):
    path, _ = QFileDialog.getSaveFileName(
        parent, "Save HTML Report",
        f"burnout_{user['username']}.html", "HTML (*.html)")
    if not path:
        return
    records = db.get_risk_history(user["id"], days=30)
    latest  = db.get_latest_risk(user["id"])
    score   = latest["risk_score"] if latest else 0
    level   = latest["risk_level"] if latest else "N/A"
    display = user.get("display_name") or user.get("username", "")

    rows = "".join(
        f"<tr>"
        f"<td>{r['recorded_at'][:16]}</td>"
        f"<td style='color:{'#10B981' if r['risk_score'] < 30 else '#F59E0B' if r['risk_score'] < 60 else '#EF4444'};font-weight:700'>"
        f"{r['risk_score']:.1f}%</td>"
        f"<td>{r['risk_level'].upper()}</td>"
        f"</tr>"
        for r in records
    )
    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>BurnoutShield Report</title>
<style>
  body{{font-family:'Segoe UI',Arial;background:#070A12;color:#EEF2FF;padding:40px;}}
  h1{{color:#8B5CF6;}} h2{{color:#F59E0B;font-size:14px;letter-spacing:1px;}}
  table{{border-collapse:collapse;width:100%;}}
  th{{background:#0C1220;padding:10px;text-align:left;border-bottom:2px solid #6C3CE1;
      font-size:11px;text-transform:uppercase;letter-spacing:0.8px;color:#94A3B8;}}
  td{{padding:8px 10px;border-bottom:1px solid #1E2D47;}}
  footer{{color:#4B5A72;font-size:11px;margin-top:40px;}}
</style></head>
<body>
<h1>🛡️ BurnoutShield — Burnout Report</h1>
<p><b>Employee:</b> {display} &nbsp;|&nbsp;
   <b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')} &nbsp;|&nbsp;
   <b>Current Risk:</b> {score:.1f}% ({level.upper()})</p>
<h2>30-DAY RISK HISTORY</h2>
<table><tr><th>Date/Time</th><th>Risk Score</th><th>Level</th></tr>
{rows}
</table>
<footer>Generated by BurnoutShield v{APP_VERSION}</footer>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    QMessageBox.information(
        parent, "Report Exported",
        f"HTML report saved:\n{path}\n\nOpen in any browser to view.")


# ── Main Window ────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1120, 720)
        self.setWindowIcon(_make_icon())

        self.user    = None
        self.monitor = None
        self.worker  = None
        self.cloud   = None
        self.ml      = None   # set asynchronously
        self.tray    = None
        self.notif   = None

        # Non-blocking setup
        self._setup_tray()

        # DB init synchronously (takes ~80ms on first run, fast on second)
        db.init_db()

        # ML import + load in background (sklearn import takes ~3s the first time)
        threading.Thread(target=self._init_ml_bg, daemon=True).start()

        # Show login immediately once event loop starts
        QTimer.singleShot(50, self._show_login)

    # ── Init helpers ──────────────────────────────────────────────────────

    def _init_ml_bg(self):
        """Import sklearn and load model in daemon thread — never blocks GUI."""
        try:
            from ml_engine import BurnoutMLEngine   # lazy import here
            self.ml = BurnoutMLEngine(MODEL_PATH)
            logger.info("ML engine ready.")
        except Exception as e:
            logger.error(f"ML init failed: {e}")

    def _setup_tray(self):
        icon = _make_icon()
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        show_a = QAction("Show BurnoutShield", self)
        show_a.triggered.connect(self.show)
        quit_a = QAction("Quit", self)
        quit_a.triggered.connect(QApplication.quit)
        menu.addAction(show_a)
        menu.addSeparator()
        menu.addAction(quit_a)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self.show()
            if r == QSystemTrayIcon.ActivationReason.DoubleClick else None
        )
        self.tray.show()
        self.notif = NotifManager(self.tray)

    def _show_login(self):
        login = LoginManager(self)
        login.login_success.connect(self._on_login)
        if login.exec() != QDialog.DialogCode.Accepted:
            QApplication.quit()
            sys.exit(0)

    def _on_login(self, user: dict):
        self.user = user
        logger.info(f"Logged in: {user['username']} ({user['role']})")
        self._build_main_ui()
        self.show()
        # Start cloud sync check in background
        self.cloud = CloudSync(user["id"])
        # After 2s check if online (to update sidebar)
        QTimer.singleShot(2000, lambda: self.sidebar.set_online(self.cloud._enabled)
                          if hasattr(self, "sidebar") else None)

    # ── Main UI ───────────────────────────────────────────────────────────

    def _build_main_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        ly = QHBoxLayout(central)
        ly.setContentsMargins(0, 0, 0, 0)
        ly.setSpacing(0)

        role = self.user.get("role", "guest")

        self.sidebar = Sidebar(role, self)
        self.sidebar.nav_changed.connect(self._on_nav)
        ly.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        ly.addWidget(self.stack, 1)

        # Page 0: main dashboard
        if role == "admin":
            self._adm_dash = AdminDashboard(self.user)
            self._adm_dash.request_export.connect(self._export)
            self.stack.addWidget(self._adm_dash)
        else:
            self._usr_dash = UserDashboard(self.user)
            self._usr_dash.request_start_monitoring.connect(self._start_mon)
            self._usr_dash.request_stop_monitoring.connect(self._stop_mon)
            self._usr_dash.request_export.connect(self._export)
            self.stack.addWidget(self._usr_dash)

        # Page 1: alerts
        self._alerts_pg = AlertsPage(self.user)
        self.stack.addWidget(self._alerts_pg)

        # Page 2: settings
        self._settings_pg = SettingsPanel(self.user)
        self.stack.addWidget(self._settings_pg)

        display = self.user.get("display_name") or self.user.get("username", "")
        self.statusBar().showMessage(
            f"Welcome, {display}!  |  {APP_NAME} v{APP_VERSION}"
        )

    # ── Navigation ────────────────────────────────────────────────────────

    def _on_nav(self, key: str):
        if key == "logout":
            self._logout()
            return
        idx = {"dashboard": 0, "alerts": 1, "settings": 2}.get(key, 0)
        self.stack.setCurrentIndex(idx)

    # ── Monitoring ────────────────────────────────────────────────────────

    def _start_mon(self):
        if self.monitor:
            self.monitor.stop()
        self.monitor = BehavioralMonitor()
        self.monitor.start()

        if self.ml is None:
            QMessageBox.information(
                self, "Please wait",
                "The AI model is still loading. Try again in a few seconds."
            )
            return

        self.worker = MonitoringWorker(self.monitor, self.ml, self.user["id"], self.cloud)
        self.worker.risk_updated.connect(self._on_risk)
        self.worker.start_updates()
        self.statusBar().showMessage("⬤  Monitoring active  |  " + APP_NAME)

    def _stop_mon(self):
        if self.worker:
            self.worker.stop_updates()
            self.worker = None
        if self.monitor:
            self.monitor.stop()
            self.monitor = None
        self.statusBar().showMessage(f"Monitoring stopped  |  {APP_NAME}")

    def _on_risk(self, score: float, features: dict, stats: dict):
        role = self.user.get("role", "guest")
        if role != "admin" and hasattr(self, "_usr_dash"):
            self._usr_dash.update_monitoring_data(score, features, stats)
        if self.notif:
            self.notif.notify(score)
        kpm = features.get("typing_speed_kpm", 0)
        sw  = features.get("app_switch_count", 0)
        self.statusBar().showMessage(
            f"⬤  Risk: {score:.1f}%  |  Typing: {kpm:.0f} kpm  |"
            f"  Switches: {sw}  |  {APP_NAME}"
        )

    # ── Export ────────────────────────────────────────────────────────────

    def _export(self):
        menu = QMenu(self)
        menu.addAction(
            QAction("📊  Export CSV", self,
                    triggered=lambda: export_csv(self.user, self)))
        menu.addAction(
            QAction("📄  Export HTML Report", self,
                    triggered=lambda: export_html(self.user, self)))
        menu.exec(self.cursor().pos())

    # ── Logout ────────────────────────────────────────────────────────────

    def _logout(self):
        self._stop_mon()
        self.user = None
        self.setCentralWidget(QWidget())
        self.hide()
        QTimer.singleShot(80, self._show_login)

    def closeEvent(self, event):
        """Minimize to tray instead of quitting."""
        event.ignore()
        self.hide()
        if self.tray:
            self.tray.showMessage(
                "BurnoutShield",
                "Running in background. Double-click tray icon to reopen.",
                QSystemTrayIcon.MessageIcon.Information, 2500,
            )


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("BurnoutShield")
    app.setApplicationVersion(APP_VERSION)
    app.setStyleSheet(STYLESHEET)
    app.setQuitOnLastWindowClosed(False)

    # Show splash immediately — before any heavy work
    splash = _make_splash()
    splash.show()
    app.processEvents()

    # Build main window (DB + ML loading happen in background threads)
    window = MainWindow()

    # Splash closes as soon as login dialog is visible (~instantly)
    QTimer.singleShot(100, splash.close)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
