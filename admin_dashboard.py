"""Admin Dashboard v2 — fixed."""

from datetime import datetime
from typing import List, Dict

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QDialog, QLineEdit, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont

import database as db
from config import COLORS
from user_dashboard import MetricCard, TrendChartWidget


# ── Risk badge ─────────────────────────────────────────────────────────────────

class RiskBadge(QLabel):
    def __init__(self, level: str, score: float = 0, parent=None):
        super().__init__(parent)
        _clr = {
            "low":      (COLORS["risk_low"],      "#061A0E"),
            "medium":   (COLORS["risk_medium"],   "#1A1100"),
            "high":     (COLORS["risk_high"],     "#1A0808"),
            "critical": (COLORS["risk_critical"], "#160404"),
            "unknown":  (COLORS["text_muted"],    COLORS["bg_card"]),
        }
        fg, bg = _clr.get(level, _clr["unknown"])
        txt = f"  {level.upper()}  {score:.0f}%  " if score else "  N/A  "
        self.setText(txt)
        self.setStyleSheet(
            f"color:{fg};background:{bg};border-radius:10px;"
            f"padding:3px 8px;font-weight:700;font-size:11px;border:1px solid {fg}22;"
        )
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)


# ── Invite key dialog ──────────────────────────────────────────────────────────

class InviteKeyDialog(QDialog):
    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Invite Key Generated")
        self.setFixedWidth(440)
        self._build(key)

    def _build(self, key: str):
        ly = QVBoxLayout(self)
        ly.setContentsMargins(28, 24, 28, 24)
        ly.setSpacing(12)

        title = QLabel("✅  Invite Key Created")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        ly.addWidget(title)

        desc = QLabel("Share this key with your new employee.\nKey expires in 7 days — one use only.")
        desc.setStyleSheet(f"color:{COLORS['text_secondary']};font-size:12px;")
        desc.setWordWrap(True)
        ly.addWidget(desc)

        kf = QLineEdit(key)
        kf.setReadOnly(True)
        kf.setFont(QFont("Courier New", 14, QFont.Weight.Bold))
        kf.setAlignment(Qt.AlignmentFlag.AlignCenter)
        kf.setStyleSheet(
            f"background:{COLORS['bg_card']};border:2px solid {COLORS['accent_purple']};"
            f"border-radius:8px;padding:12px;color:{COLORS['accent_gold']};letter-spacing:1px;"
        )
        ly.addWidget(kf)

        copy_btn = QPushButton("📋  Copy to Clipboard")
        copy_btn.clicked.connect(lambda: self._copy(key))
        ly.addWidget(copy_btn)

        close = QPushButton("Done")
        close.setProperty("secondary", "true")
        close.clicked.connect(self.accept)
        ly.addWidget(close)

    def _copy(self, key: str):
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(key)
        QMessageBox.information(self, "Copied", "Invite key copied to clipboard!")


# ── Employee detail dialog ─────────────────────────────────────────────────────

class EmployeeDetailDialog(QDialog):
    def __init__(self, emp: dict, parent=None):
        super().__init__(parent)
        display = emp.get("display_name") or emp.get("username", "Employee")
        self.setWindowTitle(f"Employee — {display}")
        self.setMinimumSize(620, 520)
        self._build(emp)

    def _build(self, emp: dict):
        ly = QVBoxLayout(self)
        ly.setContentsMargins(24, 20, 24, 20)
        ly.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        display = emp.get("display_name") or emp.get("username", "")
        name = QLabel(f"👤  {display}")
        name.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        hdr.addWidget(name)
        hdr.addStretch()
        score = emp.get("risk_score") or 0
        level = emp.get("risk_level") or "unknown"
        hdr.addWidget(RiskBadge(level, score))
        ly.addLayout(hdr)

        # Stats row
        stats = QHBoxLayout()
        stats.setSpacing(10)
        last_login = emp.get("last_login", "Never")
        if last_login and last_login != "Never":
            try:
                last_login = datetime.fromisoformat(str(last_login)).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass
        for lbl, val in [
            ("Last Login",  str(last_login)),
            ("Username",    emp.get("username", "")),
            ("Risk Level",  level.upper()),
            ("Risk Score",  f"{score:.1f}%"),
        ]:
            box = QWidget()
            box.setStyleSheet(
                f"background:{COLORS['bg_card']};border-radius:8px;"
                f"border:1px solid {COLORS['border']};"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            v = QLabel(val)
            v.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
            l = QLabel(lbl)
            l.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
            bl.addWidget(v); bl.addWidget(l)
            stats.addWidget(box)
        ly.addLayout(stats)

        chart_lbl = QLabel("📈  7-Day Risk Trend")
        chart_lbl.setStyleSheet(f"font-size:13px;font-weight:700;color:{COLORS['accent_gold']};")
        ly.addWidget(chart_lbl)

        chart = TrendChartWidget()
        chart.setMinimumHeight(200)
        chart.set_data(db.get_risk_history(emp["id"], days=7))
        ly.addWidget(chart)

        close = QPushButton("Close")
        close.setProperty("secondary", "true")
        close.clicked.connect(self.accept)
        ly.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)


# ── Summary bar ────────────────────────────────────────────────────────────────

class SummaryBar(QWidget):
    def __init__(self, company_id: int, parent=None):
        super().__init__(parent)
        self.cid = company_id
        ly = QHBoxLayout(self)
        ly.setContentsMargins(0, 0, 0, 0)
        ly.setSpacing(12)
        self._cards: Dict[str, MetricCard] = {}
        for key, icon, lbl, val, color in [
            ("total",    "👥", "Total Employees", "0",  None),
            ("avg_risk", "📊", "Avg Risk Score",  "0%", None),
            ("high",     "⚠️", "High Risk",       "0",  COLORS["risk_high"]),
            ("healthy",  "✅", "Healthy",          "0",  COLORS["risk_low"]),
        ]:
            card = MetricCard(icon, lbl, val, color)
            card.setFixedHeight(112)
            self._cards[key] = card
            ly.addWidget(card)
        self.refresh()

    def refresh(self):
        s = db.get_company_risk_summary(self.cid)
        self._cards["total"].update(str(s.get("total", 0)))
        avg = s.get("avg_risk", 0)
        col = (COLORS["risk_low"] if avg < 30 else
               COLORS["risk_medium"] if avg < 60 else COLORS["risk_high"])
        self._cards["avg_risk"].update(f"{avg:.1f}%", col)
        hr = s.get("high_risk", 0)
        self._cards["high"].update(str(hr), COLORS["risk_high"] if hr > 0 else COLORS["text_muted"])
        self._cards["healthy"].update(str(s.get("low_risk", 0)), COLORS["risk_low"])


# ── Admin dashboard ────────────────────────────────────────────────────────────

class AdminDashboard(QWidget):
    request_export = pyqtSignal()

    def __init__(self, user: dict, parent=None):
        super().__init__(parent)
        self.user = user
        self.cid  = user.get("company_id")
        self._build()
        self.refresh_data()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_data)
        self._timer.start(15_000)

    def _build(self):
        ly = QVBoxLayout(self)
        ly.setContentsMargins(22, 16, 22, 16)
        ly.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        company = self.user.get("company_name", "Company")
        display = self.user.get("display_name") or self.user.get("username", "Admin")
        title = QLabel(f"🏢  {company}  ·  Admin: {display}")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        hdr.addWidget(title)
        hdr.addStretch()

        for text, slot, danger in [
            ("➕  Generate Invite Key", self._gen_invite,    False),
            ("📤  Export",              self.request_export.emit, False),
            ("🔄",                      self.refresh_data,   False),
        ]:
            btn = QPushButton(text)
            btn.setMinimumHeight(38)
            if text == "🔄":
                btn.setFixedWidth(42)
                btn.setProperty("secondary", "true")
            elif "Export" in text:
                btn.setProperty("secondary", "true")
            btn.clicked.connect(slot)
            hdr.addWidget(btn)
        ly.addLayout(hdr)

        # Summary cards
        self._summary = SummaryBar(self.cid)
        ly.addWidget(self._summary)

        # Table header
        tbl_hdr = QLabel("👥  Employee Overview")
        tbl_hdr.setStyleSheet(
            f"font-size:13px;font-weight:700;color:{COLORS['accent_gold']};letter-spacing:0.5px;"
        )
        ly.addWidget(tbl_hdr)

        # Employee table
        self._table = QTableWidget()
        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(
            ["Employee", "Username", "Risk Level", "Score", "Last Active", "Details"])
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(5, 90)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)
        ly.addWidget(self._table, 1)

        tip = QLabel(
            "💡  Click 'View' to see any employee's detailed 7-day trend and behavioral breakdown."
        )
        tip.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
        ly.addWidget(tip)

    def refresh_data(self):
        self._summary.refresh()
        emps = db.get_company_employees(self.cid)
        self._table.setRowCount(0)

        for emp in emps:
            r     = self._table.rowCount()
            self._table.insertRow(r)
            display   = emp.get("display_name") or emp.get("username", "")
            username  = emp.get("username", "")
            score     = emp.get("risk_score") or 0
            level     = emp.get("risk_level") or "unknown"
            last_login = emp.get("last_login", "Never")
            if last_login and last_login != "Never":
                try:
                    last_login = datetime.fromisoformat(str(last_login)).strftime("%m/%d %H:%M")
                except Exception:
                    pass

            def _cell(text, align=Qt.AlignmentFlag.AlignCenter) -> QTableWidgetItem:
                it = QTableWidgetItem(str(text))
                it.setTextAlignment(align)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                return it

            self._table.setItem(r, 0, _cell(display,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter))
            self._table.setItem(r, 1, _cell(username))
            self._table.setCellWidget(r, 2, RiskBadge(level, score))
            self._table.setItem(r, 3, _cell(f"{score:.1f}%" if score else "—"))
            self._table.setItem(r, 4, _cell(str(last_login)))

            view_btn = QPushButton("View")
            view_btn.setFixedHeight(30)
            view_btn.setStyleSheet(
                f"background:{COLORS['accent_purple']};color:white;"
                f"border-radius:6px;font-size:11px;margin:4px;"
            )
            view_btn.clicked.connect(lambda _, e=emp: EmployeeDetailDialog(e, self).exec())
            self._table.setCellWidget(r, 5, view_btn)
            self._table.setRowHeight(r, 48)

    def _gen_invite(self):
        key = db.generate_invite_key(self.cid, self.user["id"])
        InviteKeyDialog(key, self).exec()
