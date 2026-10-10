"""User Dashboard v2 — gauge, 7-day trend, 5 new behavioral metrics."""

import json
import math
from datetime import datetime
from typing import Dict, List, Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout, QSizePolicy
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QRectF
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QLinearGradient, QPainterPath
)

import database as db
from config import COLORS, RISK_LOW, RISK_MEDIUM, RISK_HIGH


# ── Circular Risk Gauge ────────────────────────────────────────────────────────

class RiskGaugeWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.risk_score = 0.0
        self.risk_level = "low"
        self._anim_score = 0.0
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._animate_step)
        self.setMinimumSize(220, 240)
        self.setFixedHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_risk(self, score: float, level: str):
        self.risk_level = level
        # Animate toward new score
        self._target = score
        self.risk_score = score
        if not self._anim_timer.isActive():
            self._anim_timer.start(16)

    def _animate_step(self):
        diff = self._target - self._anim_score
        if abs(diff) < 0.5:
            self._anim_score = self._target
            self._anim_timer.stop()
        else:
            self._anim_score += diff * 0.12
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w // 2, h // 2 + 8
        r = min(w, h) * 0.40

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        # Track arc
        pen_bg = QPen(QColor(COLORS["bg_card"]), 18, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap)
        p.setPen(pen_bg)
        p.drawArc(rect, 215 * 16, -250 * 16)

        # Colored arc
        if self._anim_score > 0:
            color = self._risk_color(self._anim_score)
            pen_fg = QPen(QColor(color), 18, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap)
            p.setPen(pen_fg)
            span = int(-250 * (self._anim_score / 100) * 16)
            p.drawArc(rect, 215 * 16, span)

        # Glow effect for high risk
        if self._anim_score >= RISK_HIGH:
            glow_color = QColor(self._risk_color(self._anim_score))
            glow_color.setAlpha(40)
            pen_glow = QPen(glow_color, 28, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_glow)
            p.drawArc(rect, 215 * 16, int(-250 * (self._anim_score / 100) * 16))

        # Score
        p.setPen(QColor(COLORS["text_primary"]))
        p.setFont(QFont("Segoe UI", 34, QFont.Weight.Bold))
        p.drawText(QRectF(cx - 65, cy - 38, 130, 52),
                   Qt.AlignmentFlag.AlignCenter, f"{self._anim_score:.0f}")

        # % label
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor(COLORS["text_muted"]))
        p.drawText(QRectF(cx - 40, cy + 18, 80, 18),
                   Qt.AlignmentFlag.AlignCenter, "% Burnout Risk")

        # Level badge
        color = self._risk_color(self._anim_score)
        p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        p.setPen(QColor(color))
        p.drawText(QRectF(cx - 60, cy + 38, 120, 22),
                   Qt.AlignmentFlag.AlignCenter, self.risk_level.upper())

    @staticmethod
    def _risk_color(score: float) -> str:
        if score < RISK_LOW:    return COLORS["risk_low"]
        if score < RISK_MEDIUM: return COLORS["risk_medium"]
        if score < RISK_HIGH:   return COLORS["risk_high"]
        return COLORS["risk_critical"]


# ── 7-Day Trend Chart ─────────────────────────────────────────────────────────

class TrendChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: List[Dict] = []
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, records: List[Dict]):
        self.data = records
        self.update()

    def paintEvent(self, event):
        if not self.data:
            p = QPainter(self)
            p.setPen(QColor(COLORS["text_muted"]))
            p.setFont(QFont("Segoe UI", 11))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Start monitoring to see your 7-day burnout trend.")
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width() - 60, self.height() - 50
        ox, oy = 50, 10

        scores = [r["risk_score"] for r in self.data]
        n = len(scores)

        # Grid
        for pct in [0, 25, 50, 75, 100]:
            y = oy + H - int(H * pct / 100)
            p.setPen(QPen(QColor(COLORS["border"]), 1, Qt.PenStyle.DashLine))
            p.drawLine(ox, y, ox + W, y)
            p.setPen(QColor(COLORS["text_muted"]))
            p.setFont(QFont("Segoe UI", 8))
            p.drawText(0, y - 7, ox - 4, 16,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(pct))
            # Threshold labels
            if pct == RISK_LOW:
                p.drawText(ox + W + 2, y - 7, 30, 14, 0, "Low")
            if pct == RISK_MEDIUM:
                p.drawText(ox + W + 2, y - 7, 30, 14, 0, "Med")

        if n < 2:
            return

        xs = [ox + int(W * i / (n - 1)) for i in range(n)]
        ys = [oy + H - int(H * s / 100) for s in scores]

        # Gradient fill
        path = QPainterPath()
        path.moveTo(xs[0], oy + H)
        path.lineTo(xs[0], ys[0])
        for i in range(1, n):
            path.lineTo(xs[i], ys[i])
        path.lineTo(xs[-1], oy + H)
        path.closeSubpath()
        grad = QLinearGradient(0, oy, 0, oy + H)
        grad.setColorAt(0, QColor(108, 60, 225, 100))
        grad.setColorAt(1, QColor(108, 60, 225, 5))
        p.fillPath(path, QBrush(grad))

        # Line
        pen = QPen(QColor(COLORS["accent_purple"]), 2.5,
                   Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                   Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        for i in range(1, n):
            p.drawLine(xs[i-1], ys[i-1], xs[i], ys[i])

        # Dots + date labels
        for i, (x, y, score) in enumerate(zip(xs, ys, scores)):
            c = (COLORS["risk_low"] if score < RISK_LOW else
                 COLORS["risk_medium"] if score < RISK_MEDIUM else
                 COLORS["risk_high"] if score < RISK_HIGH else
                 COLORS["risk_critical"])
            p.setBrush(QBrush(QColor(c)))
            p.setPen(QPen(QColor("white"), 1.5))
            p.drawEllipse(x - 5, y - 5, 10, 10)
            try:
                dt = datetime.fromisoformat(self.data[i]["recorded_at"])
                ds = dt.strftime("%m/%d")
            except Exception:
                ds = f"D{i+1}"
            p.setPen(QColor(COLORS["text_muted"]))
            p.setFont(QFont("Segoe UI", 8))
            p.drawText(x - 20, oy + H + 6, 40, 16, Qt.AlignmentFlag.AlignCenter, ds)


# ── Metric Card ───────────────────────────────────────────────────────────────

class MetricCard(QFrame):
    def __init__(self, icon: str, label: str, value: str, color: str = None, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background: {COLORS['bg_card']};
                border: 1px solid {COLORS['border']};
                border-radius: 12px;
            }}
        """)
        ly = QVBoxLayout(self)
        ly.setContentsMargins(14, 12, 14, 12)
        ly.setSpacing(4)

        top = QHBoxLayout()
        ic = QLabel(icon)
        ic.setFont(QFont("Segoe UI", 18))
        ic.setStyleSheet("background:transparent;border:none;")
        top.addWidget(ic)
        top.addStretch()
        ly.addLayout(top)

        self._val = QLabel(value)
        self._val.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        c = color or COLORS["text_primary"]
        self._val.setStyleSheet(f"color:{c};background:transparent;border:none;")
        ly.addWidget(self._val)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;background:transparent;border:none;")
        ly.addWidget(lbl)

    def update(self, value: str, color: str = None):
        self._val.setText(value)
        if color:
            self._val.setStyleSheet(f"color:{color};background:transparent;border:none;"
                                    f"font-size:20px;font-weight:bold;")


# ── Alert Item ────────────────────────────────────────────────────────────────

class AlertsPanel(QWidget):
    def __init__(self, user_id: int, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        ly = QVBoxLayout(self)
        ly.setContentsMargins(0, 0, 0, 0)
        ly.setSpacing(8)

        hdr = QHBoxLayout()
        t = QLabel("🔔  Recent Alerts")
        t.setStyleSheet(f"font-size:13px;font-weight:700;color:{COLORS['accent_gold']};")
        hdr.addWidget(t)
        hdr.addStretch()
        mr = QPushButton("Mark All Read")
        mr.setProperty("secondary", "true")
        mr.setFixedHeight(28)
        mr.setStyleSheet(f"background:{COLORS['bg_card']};border:1px solid {COLORS['border']};"
                         f"border-radius:6px;color:{COLORS['text_muted']};font-size:11px;padding:0 10px;")
        mr.clicked.connect(lambda: (db.mark_alerts_read(self.user_id), self.refresh()))
        hdr.addWidget(mr)
        ly.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMaximumHeight(180)
        scroll.setStyleSheet("border:none;")
        self._container = QWidget()
        self._cly = QVBoxLayout(self._container)
        self._cly.setSpacing(6)
        self._cly.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self._container)
        ly.addWidget(scroll)
        self.refresh()

    def refresh(self):
        while self._cly.count():
            item = self._cly.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        alerts = db.get_alerts(self.user_id)
        if not alerts:
            no = QLabel("✅  No alerts — you're doing great!")
            no.setStyleSheet(f"color:{COLORS['risk_low']};padding:10px;font-size:12px;")
            self._cly.addWidget(no)
            return
        for a in alerts[:12]:
            score = a.get("risk_score", 0)
            bc = (COLORS["risk_low"] if score < 30 else COLORS["risk_medium"]
                  if score < 60 else COLORS["risk_high"])
            bg = COLORS["bg_card"] if a.get("is_read") else COLORS["bg_secondary"]
            fr = QFrame()
            fr.setStyleSheet(f"QFrame{{background:{bg};border-left:3px solid {bc};"
                             f"border-radius:6px;padding:2px;}}")
            rl = QHBoxLayout(fr)
            rl.setContentsMargins(10, 6, 10, 6)
            ic = QLabel("🟢" if score < 30 else "🟡" if score < 60 else "🔴")
            ic.setStyleSheet("background:transparent;border:none;")
            ic.setFixedWidth(22)
            rl.addWidget(ic)
            ml = QLabel(a["message"])
            ml.setWordWrap(True)
            ml.setStyleSheet(f"color:{COLORS['text_primary']};background:transparent;border:none;font-size:11px;")
            rl.addWidget(ml, 1)
            try:
                ts = datetime.fromisoformat(a["created_at"]).strftime("%m/%d %H:%M")
            except Exception:
                ts = ""
            tl = QLabel(ts)
            tl.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;background:transparent;border:none;")
            rl.addWidget(tl)
            self._cly.addWidget(fr)
        self._cly.addStretch()


# ── Main User Dashboard ───────────────────────────────────────────────────────

class UserDashboard(QWidget):
    request_stop_monitoring  = pyqtSignal()
    request_start_monitoring = pyqtSignal()
    request_export           = pyqtSignal()

    def __init__(self, user: dict, parent=None):
        super().__init__(parent)
        self.user = user
        self._monitoring = False
        self._setup_ui()
        self.refresh_data()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self.refresh_data)
        self._refresh_timer.start(10_000)

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 16, 22, 16)
        root.setSpacing(14)

        # ── Header ──────────────────────────────────────────────────────────
        hdr = QHBoxLayout()
        role_icon = {"employee": "👤", "guest": "👥"}.get(self.user.get("role"), "👤")
        display = self.user.get("display_name") or self.user.get("username", "User")
        name_lbl = QLabel(f"{role_icon}  {display}")
        name_lbl.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        hdr.addWidget(name_lbl)
        if self.user.get("company_name"):
            co = QLabel(f"  ·  {self.user['company_name']}")
            co.setStyleSheet(f"color:{COLORS['text_muted']};font-size:12px;")
            hdr.addWidget(co)
        hdr.addStretch()

        self._mon_btn = QPushButton("▶  Start Monitoring")
        self._mon_btn.setMinimumWidth(168)
        self._mon_btn.setMinimumHeight(38)
        self._mon_btn.clicked.connect(self._toggle_monitoring)
        hdr.addWidget(self._mon_btn)

        exp_btn = QPushButton("📤  Export")
        exp_btn.setProperty("secondary", "true")
        exp_btn.setMinimumWidth(100)
        exp_btn.setMinimumHeight(38)
        exp_btn.clicked.connect(self.request_export.emit)
        hdr.addWidget(exp_btn)
        root.addLayout(hdr)

        # ── Gauge + metrics ──────────────────────────────────────────────────
        middle = QHBoxLayout()
        middle.setSpacing(14)

        # Gauge card
        gc = QFrame()
        gc.setStyleSheet(f"QFrame{{background:{COLORS['bg_card']};border:1px solid {COLORS['border']};"
                         f"border-radius:14px;}}")
        gcl = QVBoxLayout(gc)
        gcl.setContentsMargins(18, 16, 18, 12)
        gauge_title = QLabel("Current Burnout Risk")
        gauge_title.setStyleSheet(f"font-size:12px;font-weight:700;color:{COLORS['accent_gold']};letter-spacing:0.5px;")
        gauge_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gcl.addWidget(gauge_title)
        self.gauge = RiskGaugeWidget()
        gcl.addWidget(self.gauge)
        self._mon_status = QLabel("⬤  Monitoring: Inactive")
        self._mon_status.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
        self._mon_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gcl.addWidget(self._mon_status)
        middle.addWidget(gc, 2)

        # Metrics grid (5 behavioral signals + risk)
        right = QVBoxLayout()
        right.setSpacing(10)
        mtitle = QLabel("📊  Behavioral Signals")
        mtitle.setStyleSheet(f"font-size:12px;font-weight:700;color:{COLORS['accent_gold']};letter-spacing:0.5px;")
        right.addWidget(mtitle)

        grid = QGridLayout()
        grid.setSpacing(8)
        self._cards: Dict[str, MetricCard] = {}
        metrics = [
            ("typing_spd",  "⌨️",  "Typing Speed",     "0 kpm",  None),
            ("backspace",   "⌫",   "Backspace Freq",   "0%",     None),
            ("idle",        "🕐",  "Idle Time",        "0 s",    None),
            ("app_sw",      "🔄",  "App Switches",     "0",      None),
            ("session",     "⏱️",  "Session Duration", "0 min",  None),
            ("risk",        "🎯",  "Risk Score",       "0%",     COLORS["accent_purple"]),
        ]
        for i, (key, icon, lbl, val, color) in enumerate(metrics):
            card = MetricCard(icon, lbl, val, color)
            card.setFixedHeight(108)
            self._cards[key] = card
            grid.addWidget(card, i // 2, i % 2)
        right.addLayout(grid)
        middle.addLayout(right, 3)
        root.addLayout(middle)

        # ── 7-day trend ──────────────────────────────────────────────────────
        tc = QFrame()
        tc.setStyleSheet(f"QFrame{{background:{COLORS['bg_card']};border:1px solid {COLORS['border']};"
                         f"border-radius:14px;}}")
        tcl = QVBoxLayout(tc)
        tcl.setContentsMargins(18, 14, 18, 14)
        trend_lbl = QLabel("📈  7-Day Burnout Trend")
        trend_lbl.setStyleSheet(f"font-size:12px;font-weight:700;color:{COLORS['accent_gold']};letter-spacing:0.5px;")
        tcl.addWidget(trend_lbl)
        self._trend = TrendChartWidget()
        tcl.addWidget(self._trend)
        root.addWidget(tc)

        # ── Alerts ───────────────────────────────────────────────────────────
        self._alerts = AlertsPanel(self.user["id"])
        root.addWidget(self._alerts)

    def refresh_data(self):
        latest = db.get_latest_risk(self.user["id"])
        if latest:
            s = latest["risk_score"]
            lv = latest["risk_level"]
            self.gauge.set_risk(s, lv)
            c = (COLORS["risk_low"] if s < 30 else COLORS["risk_medium"]
                 if s < 60 else COLORS["risk_high"] if s < 80 else COLORS["risk_critical"])
            self._cards["risk"].update(f"{s:.1f}%", c)
            feats = json.loads(latest.get("features", "{}"))
            kpm = feats.get("typing_speed_kpm", 0)
            self._cards["typing_spd"].update(f"{kpm:.0f} kpm")
            bf = feats.get("backspace_freq", 0) * 100
            self._cards["backspace"].update(f"{bf:.1f}%")
        self._trend.set_data(db.get_risk_history(self.user["id"], days=7))
        self._alerts.refresh()

    def update_monitoring_data(self, score: float, features: dict, session_stats: dict):
        level = ("low" if score < 30 else "medium" if score < 60 else
                 "high" if score < 80 else "critical")
        self.gauge.set_risk(score, level)
        c = (COLORS["risk_low"] if score < 30 else COLORS["risk_medium"]
             if score < 60 else COLORS["risk_high"] if score < 80 else COLORS["risk_critical"])
        self._cards["risk"].update(f"{score:.1f}%", c)

        kpm = features.get("typing_speed_kpm", 0)
        self._cards["typing_spd"].update(f"{kpm:.0f} kpm")

        bf = features.get("backspace_freq", 0) * 100
        self._cards["backspace"].update(f"{bf:.1f}%")

        idle = features.get("idle_time_sec", 0)
        self._cards["idle"].update(f"{idle:.0f} s")

        sw = features.get("app_switch_count", 0)
        self._cards["app_sw"].update(str(sw))

        dur = session_stats.get("session_duration_min", 0)
        self._cards["session"].update(f"{dur:.1f} min")

        self._alerts.refresh()

    def _toggle_monitoring(self):
        if self._monitoring:
            self._monitoring = False
            self._mon_btn.setText("▶  Start Monitoring")
            self._mon_btn.setStyleSheet("")
            self._mon_status.setText("⬤  Monitoring: Inactive")
            self._mon_status.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
            self.request_stop_monitoring.emit()
        else:
            self._monitoring = True
            self._mon_btn.setText("⏸  Stop Monitoring")
            self._mon_btn.setStyleSheet(f"background:{COLORS['risk_high']};")
            self._mon_status.setText("⬤  Monitoring: Active")
            self._mon_status.setStyleSheet(f"color:{COLORS['risk_low']};font-size:10px;")
            self.request_start_monitoring.emit()
