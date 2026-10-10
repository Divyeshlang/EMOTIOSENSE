"""
Login Manager v2
 - Employee: invite key + username/password, styled button
 - Admin: company dropdown (not admin key), New admin? Register here
 - Guest: mandatory display name
 - Employee: New employee? Register here (per tab)
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QWidget, QTabWidget, QMessageBox, QComboBox,
    QFrame, QSizePolicy, QSpacerItem
)
from PyQt6.QtCore import Qt, pyqtSignal, QPropertyAnimation, QEasingCurve, QRect
from PyQt6.QtGui import QFont, QColor, QPixmap, QPainter, QLinearGradient

import database as db
from config import COLORS, APP_NAME, APP_TAGLINE, APP_VERSION, C


# ── Utility helpers ────────────────────────────────────────────────────────────

def _label(text: str, muted: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"color: {COLORS['text_muted'] if muted else COLORS['text_secondary']};"
        f"font-size: 11px; font-weight: 600; letter-spacing: 0.5px; background:transparent;"
    )
    return lbl


def _field(placeholder: str, password: bool = False) -> QLineEdit:
    f = QLineEdit()
    f.setPlaceholderText(placeholder)
    f.setMinimumHeight(42)
    if password:
        f.setEchoMode(QLineEdit.EchoMode.Password)
    return f


def _divider() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet(f"color: {COLORS['border']}; background: {COLORS['border']}; max-height: 1px;")
    return line


def _link_btn(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setStyleSheet(
        f"background:transparent; color:{COLORS['accent_purple']}; border:none;"
        f"font-size:12px; font-weight:600; text-decoration:underline; padding:0;"
    )
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedHeight(22)
    return btn


class LoginManager(QDialog):
    """Professional login dialog — 3 tabs: Employee | Admin | Guest."""
    login_success = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Sign In")
        self.setFixedSize(520, 660)
        self.setModal(True)
        self._setup_ui()

    # ── UI Build ───────────────────────────────────────────────────────────

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_header())
        root.addWidget(self._build_body())

    def _build_header(self) -> QWidget:
        hdr = QWidget()
        hdr.setFixedHeight(130)
        hdr.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f"stop:0 #1A0540, stop:0.5 #3A1285, stop:1 {COLORS['accent_purple']});"
        )
        ly = QVBoxLayout(hdr)
        ly.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ly.setSpacing(4)

        # Shield icon + title row
        row = QHBoxLayout()
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        shield = QLabel("🛡️")
        shield.setFont(QFont("Segoe UI", 26))
        shield.setStyleSheet("background:transparent; color:white;")
        row.addWidget(shield)

        title = QLabel("BurnoutShield")
        title.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
        title.setStyleSheet("color:white; background:transparent; letter-spacing:1px;")
        row.addWidget(title)
        ly.addLayout(row)

        tagline = QLabel(APP_TAGLINE)
        tagline.setFont(QFont("Segoe UI", 10))
        tagline.setStyleSheet(f"color: {COLORS['accent_gold']}; background:transparent; letter-spacing:0.5px;")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ly.addWidget(tagline)

        return hdr

    def _build_body(self) -> QWidget:
        body = QWidget()
        body.setStyleSheet(f"background:{COLORS['bg_primary']};")
        ly = QVBoxLayout(body)
        ly.setContentsMargins(36, 24, 36, 24)
        ly.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._employee_tab(), "👤  Employee")
        self.tabs.addTab(self._admin_tab(),    "🔑  Admin")
        self.tabs.addTab(self._guest_tab(),    "👥  Personal")
        self.tabs.currentChanged.connect(self._on_tab_change)
        ly.addWidget(self.tabs)

        return body

    # ── Employee Tab ───────────────────────────────────────────────────────

    def _employee_tab(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        ly.setContentsMargins(18, 20, 18, 16)
        ly.setSpacing(10)

        # Fields
        self.e_username  = _field("Enter your username")
        self.e_password  = _field("Enter your password", password=True)

        for lbl_text, field in [
            ("USERNAME",  self.e_username),
            ("PASSWORD",  self.e_password),
        ]:
            ly.addWidget(_label(lbl_text))
            ly.addWidget(field)
            ly.addSpacing(4)

        # Sign-in button — styled gradient
        self.e_btn = QPushButton("  Sign In as Employee  ➜")
        self.e_btn.setMinimumHeight(46)
        self.e_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        self.e_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {COLORS['accent_purple']}, stop:1 {COLORS['accent_cyan']});
                color: white; border: none; border-radius: 10px;
                padding: 12px 24px; letter-spacing: 0.5px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {COLORS['accent_light']}, stop:1 #0EA5E9);
            }}
            QPushButton:pressed {{ background: {COLORS['accent_purple']}; }}
        """)
        self.e_btn.clicked.connect(self._employee_login)
        self.e_username.returnPressed.connect(self._employee_login)
        self.e_password.returnPressed.connect(self._employee_login)
        ly.addSpacing(6)
        ly.addWidget(self.e_btn)

        # Register row
        ly.addSpacing(12)
        ly.addWidget(_divider())
        ly.addSpacing(10)
        reg_row = QHBoxLayout()
        reg_row.addWidget(_label("New employee?", muted=True))
        reg_row.addSpacing(4)
        reg_lnk = _link_btn("Register here →")
        reg_lnk.clicked.connect(self._show_emp_register)
        reg_row.addWidget(reg_lnk)
        reg_row.addStretch()
        ly.addLayout(reg_row)

        # Demo hint
        ly.addSpacing(8)
        hint = QLabel("Demo: username=alice  password=emp123")
        hint.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
        ly.addWidget(hint)
        ly.addStretch()
        return w

    # ── Admin Tab ──────────────────────────────────────────────────────────

    def _admin_tab(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        ly.setContentsMargins(18, 20, 18, 16)
        ly.setSpacing(10)

        # Company dropdown
        ly.addWidget(_label("COMPANY"))
        self.a_company = QComboBox()
        self.a_company.setMinimumHeight(42)
        self.a_company.setPlaceholderText("Select your company…")
        self._reload_companies()
        ly.addWidget(self.a_company)
        ly.addSpacing(4)

        self.a_username = _field("Admin username")
        self.a_password = _field("Admin password", password=True)

        for lbl_text, field in [
            ("USERNAME", self.a_username),
            ("PASSWORD", self.a_password),
        ]:
            ly.addWidget(_label(lbl_text))
            ly.addWidget(field)
            ly.addSpacing(4)

        btn = QPushButton("  Sign In as Admin  ➜")
        btn.setMinimumHeight(46)
        btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        btn.clicked.connect(self._admin_login)
        self.a_username.returnPressed.connect(self._admin_login)
        self.a_password.returnPressed.connect(self._admin_login)
        ly.addSpacing(6)
        ly.addWidget(btn)

        # New admin register
        ly.addSpacing(12)
        ly.addWidget(_divider())
        ly.addSpacing(10)
        adm_row = QHBoxLayout()
        adm_row.addWidget(_label("New admin / company?", muted=True))
        adm_row.addSpacing(4)
        adm_lnk = _link_btn("Register here →")
        adm_lnk.clicked.connect(self._show_adm_register)
        adm_row.addWidget(adm_lnk)
        adm_row.addStretch()
        ly.addLayout(adm_row)

        # Demo hint
        ly.addSpacing(8)
        hint = QLabel("Demo: company=DemoCorp  username=admin  password=admin123")
        hint.setStyleSheet(f"color:{COLORS['text_muted']};font-size:10px;")
        ly.addWidget(hint)
        ly.addStretch()
        return w

    # ── Guest Tab ──────────────────────────────────────────────────────────

    def _guest_tab(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        ly.setContentsMargins(18, 20, 18, 16)
        ly.setSpacing(10)

        info = QLabel(
            "Monitor your own burnout — no company account needed.\n"
            "All data stays on your device. Private & secure."
        )
        info.setWordWrap(True)
        info.setStyleSheet(
            f"color:{COLORS['text_secondary']};font-size:12px;"
            f"background:{COLORS['bg_card']};padding:12px;border-radius:8px;"
            f"border:1px solid {COLORS['border']};"
        )
        ly.addWidget(info)
        ly.addSpacing(10)

        # Mandatory display name
        ly.addWidget(_label("YOUR FULL NAME  *required"))
        self.g_name = _field("e.g. John Smith")
        self.g_name.returnPressed.connect(self._guest_login)
        ly.addWidget(self.g_name)

        # Required indicator
        req = QLabel("* Display name is required to create your profile.")
        req.setStyleSheet(f"color:{COLORS['risk_medium']};font-size:10px;")
        ly.addWidget(req)

        ly.addSpacing(14)
        btn = QPushButton("  Continue as Personal User  ➜")
        btn.setMinimumHeight(46)
        btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        btn.setProperty("success", "true")
        btn.clicked.connect(self._guest_login)
        ly.addWidget(btn)
        ly.addStretch()
        return w

    # ── Tab change helpers ─────────────────────────────────────────────────

    def _on_tab_change(self, idx: int):
        if idx == 1:   # admin tab — reload companies
            self._reload_companies()

    def _reload_companies(self):
        self.a_company.clear()
        for co in db.get_all_companies():
            self.a_company.addItem(co["name"], co["id"])

    # ── Login actions ──────────────────────────────────────────────────────

    def _employee_login(self):
        username = self.e_username.text().strip()
        password = self.e_password.text()
        if not username or not password:
            self._err("Please enter your username and password.")
            return
        user = db.login_employee_by_invite(username, password)
        if user:
            self.login_success.emit(user)
            self.accept()
        else:
            self._err("Invalid username or password.")

    def _admin_login(self):
        if self.a_company.count() == 0:
            self._err("No companies found. Please register a company first.")
            return
        company_name = self.a_company.currentText()
        username = self.a_username.text().strip()
        password = self.a_password.text()
        if not username or not password:
            self._err("Please fill in all fields.")
            return
        user = db.login_admin(username, password, company_name)
        if user:
            self.login_success.emit(user)
            self.accept()
        else:
            self._err("Invalid credentials for this company.")

    def _guest_login(self):
        name = self.g_name.text().strip()
        if not name:
            self._err("Display name is required.")
            self.g_name.setFocus()
            return
        user = db.create_guest_session(name)
        self.login_success.emit(user)
        self.accept()

    # ── Registration dialogs ───────────────────────────────────────────────

    def _show_emp_register(self):
        dlg = EmployeeRegisterDialog(self)
        dlg.exec()

    def _show_adm_register(self):
        dlg = AdminRegisterDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._reload_companies()

    def _err(self, msg: str):
        QMessageBox.critical(self, "Login Failed", msg)


# ── Employee Registration ──────────────────────────────────────────────────────

class EmployeeRegisterDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Register Employee Account")
        self.setFixedWidth(460)
        self._build()

    def _build(self):
        ly = QVBoxLayout(self)
        ly.setContentsMargins(32, 28, 32, 28)
        ly.setSpacing(10)

        # Title bar
        title = QLabel("Create Employee Account")
        title.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        sub   = QLabel("You need an invite key from your company admin.")
        sub.setStyleSheet(f"color:{COLORS['text_muted']};font-size:11px;")
        ly.addWidget(title)
        ly.addWidget(sub)
        ly.addSpacing(8)

        fields = [
            ("DISPLAY NAME",        "f_display",  "Your full name",               False),
            ("USERNAME",            "f_username", "Choose a unique username",      False),
            ("PASSWORD",            "f_password", "At least 8 characters",         True),
            ("CONFIRM PASSWORD",    "f_confirm",  "Re-enter your password",        True),
            ("INVITE KEY",          "f_invite",   "e.g.  EMP-A1B2C3D4E5F6G7H8",  False),
        ]
        for lbl, attr, ph, pw in fields:
            ly.addWidget(_label(lbl))
            f = _field(ph, password=pw)
            setattr(self, attr, f)
            ly.addWidget(f)
            ly.addSpacing(3)

        ly.addSpacing(10)
        btn = QPushButton("Create Account")
        btn.setMinimumHeight(46)
        btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        btn.clicked.connect(self._register)
        ly.addWidget(btn)

    def _register(self):
        display  = self.f_display.text().strip()
        username = self.f_username.text().strip()
        password = self.f_password.text()
        confirm  = self.f_confirm.text()
        invite   = self.f_invite.text().strip()

        if not all([display, username, password, confirm, invite]):
            QMessageBox.warning(self, "Error", "Please fill in all fields.")
            return
        if password != confirm:
            QMessageBox.warning(self, "Error", "Passwords do not match.")
            return
        if len(password) < 8:
            QMessageBox.warning(self, "Error", "Password must be at least 8 characters.")
            return

        ok, msg = db.register_employee(username, display, password, invite)
        if ok:
            QMessageBox.information(self, "✅ Success",
                f"Account created for '{display}'!\nYou can now sign in as '{username}'.")
            self.accept()
        else:
            QMessageBox.critical(self, "Registration Failed", msg)


# ── Admin Registration ─────────────────────────────────────────────────────────

class AdminRegisterDialog(QDialog):
    """Register a brand-new company + admin account."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Register New Company & Admin")
        self.setFixedWidth(460)
        self._build()

    def _build(self):
        ly = QVBoxLayout(self)
        ly.setContentsMargins(32, 28, 32, 28)
        ly.setSpacing(10)

        title = QLabel("Register New Company")
        title.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        sub   = QLabel("Creates your company + your admin account in one step.")
        sub.setStyleSheet(f"color:{COLORS['text_muted']};font-size:11px;")
        ly.addWidget(title)
        ly.addWidget(sub)
        ly.addSpacing(8)

        ly.addWidget(_divider())
        ly.addSpacing(6)

        co_hdr = QLabel("COMPANY DETAILS")
        co_hdr.setStyleSheet(f"color:{COLORS['accent_gold']};font-weight:700;font-size:11px;letter-spacing:1px;")
        ly.addWidget(co_hdr)

        ly.addWidget(_label("COMPANY NAME"))
        self.f_company = _field("e.g. Acme Corporation")
        ly.addWidget(self.f_company)
        ly.addSpacing(10)

        adm_hdr = QLabel("ADMIN ACCOUNT")
        adm_hdr.setStyleSheet(f"color:{COLORS['accent_gold']};font-weight:700;font-size:11px;letter-spacing:1px;")
        ly.addWidget(adm_hdr)

        fields = [
            ("DISPLAY NAME",     "f_display",  "Admin full name",      False),
            ("USERNAME",         "f_username", "Choose admin username", False),
            ("PASSWORD",         "f_password", "At least 8 characters",True),
            ("CONFIRM PASSWORD", "f_confirm",  "Re-enter password",    True),
        ]
        for lbl, attr, ph, pw in fields:
            ly.addWidget(_label(lbl))
            f = _field(ph, password=pw)
            setattr(self, attr, f)
            ly.addWidget(f)
            ly.addSpacing(3)

        ly.addSpacing(10)
        btn = QPushButton("Register Company & Admin")
        btn.setMinimumHeight(46)
        btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        btn.clicked.connect(self._register)
        ly.addWidget(btn)

    def _register(self):
        company  = self.f_company.text().strip()
        display  = self.f_display.text().strip()
        username = self.f_username.text().strip()
        password = self.f_password.text()
        confirm  = self.f_confirm.text()

        if not all([company, display, username, password, confirm]):
            QMessageBox.warning(self, "Error", "Please fill in all fields.")
            return
        if password != confirm:
            QMessageBox.warning(self, "Error", "Passwords do not match.")
            return
        if len(password) < 8:
            QMessageBox.warning(self, "Error", "Password must be at least 8 characters.")
            return

        ok, msg = db.register_admin(username, display, password, company)
        if ok:
            QMessageBox.information(self, "✅ Company Registered",
                f"{msg}\n\nYou can now log in as '{username}' under '{company}'.")
            self.accept()
        else:
            QMessageBox.critical(self, "Registration Failed", msg)
