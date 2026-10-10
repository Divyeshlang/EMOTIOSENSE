"""Configuration — BurnoutShield v2."""
import os

APP_NAME    = "BurnoutShield — Emotional Burnout Detection"
APP_VERSION = "2.0.0"
APP_TAGLINE = "Behavioral AI for Workplace Wellbeing"

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
USER_DATA_DIR = os.path.join(os.path.expanduser("~"), ".burnoutshield")
DB_PATH       = os.path.join(USER_DATA_DIR, "burnout.db")
LOG_PATH      = os.path.join(USER_DATA_DIR, "app.log")
MODEL_PATH    = os.path.join(BASE_DIR, "ml_model.pkl")
os.makedirs(USER_DATA_DIR, exist_ok=True)

# ── Distributed / Network ──────────────────────────────────────────────────────
# Override with env var:  export BURNOUT_SERVER_URL=https://your-app.onrender.com
SERVER_URL      = os.environ.get("BURNOUT_SERVER_URL", "http://localhost:8000").rstrip("/")
API_BASE        = f"{SERVER_URL}/api"
SYNC_INTERVAL_MS = 30_000   # ms between cloud sync
REQUEST_TIMEOUT  = 10       # seconds

# ── Risk thresholds ────────────────────────────────────────────────────────────
RISK_LOW    = 30
RISK_MEDIUM = 60
RISK_HIGH   = 80

# ── Monitoring ─────────────────────────────────────────────────────────────────
MONITOR_UPDATE_INTERVAL_MS = 5_000
KEYSTROKE_BUFFER_SIZE = 500

# ── Colors ─────────────────────────────────────────────────────────────────────
C = {
    "bg0": "#070A12", "bg1": "#0C1220", "bg2": "#111827",
    "bg3": "#1A2540", "bg4": "#1E2D47",
    "pu":  "#6C3CE1", "pu2": "#8B5CF6", "pu3": "#4F25B0",
    "go":  "#F59E0B", "cy": "#06B6D4",
    "t0":  "#EEF2FF", "t1": "#94A3B8", "t2": "#4B5A72",
    "gr":  "#10B981", "ye": "#F59E0B", "re": "#EF4444", "re2": "#DC2626",
    "bd":  "#1E2D47", "bd2": "#6C3CE1",
}
COLORS = {
    "bg_primary":    C["bg0"],  "bg_secondary":  C["bg1"],
    "bg_card":       C["bg2"],  "bg_hover":      C["bg3"],
    "accent_purple": C["pu"],   "accent_light":  C["pu2"],
    "accent_gold":   C["go"],   "accent_cyan":   C["cy"],
    "text_primary":  C["t0"],   "text_secondary":C["t1"],
    "text_muted":    C["t2"],
    "risk_low":      C["gr"],   "risk_medium":   C["ye"],
    "risk_high":     C["re"],   "risk_critical": C["re2"],
    "border":        C["bd"],   "border_focus":  C["bd2"],
    "success":       C["gr"],   "info":          C["cy"],
}

STYLESHEET = f"""
QMainWindow,QDialog,QWidget{{background:{C['bg0']};color:{C['t0']};
  font-family:'Segoe UI','Inter',Arial,sans-serif;font-size:13px;}}

QScrollBar:vertical{{background:{C['bg1']};width:6px;border-radius:3px;margin:0;}}
QScrollBar::handle:vertical{{background:{C['bg4']};border-radius:3px;min-height:30px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
QScrollBar:horizontal{{background:{C['bg1']};height:6px;border-radius:3px;}}
QScrollBar::handle:horizontal{{background:{C['bg4']};border-radius:3px;}}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{{width:0;}}

QPushButton{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {C['pu']},stop:1 {C['pu3']});
  color:white;border:none;border-radius:8px;padding:10px 22px;
  font-size:13px;font-weight:600;min-height:38px;letter-spacing:0.3px;}}
QPushButton:hover{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {C['pu2']},stop:1 {C['pu']});}}
QPushButton:pressed{{background:{C['pu3']};}}
QPushButton:disabled{{background:#1E2540;color:{C['t2']};}}
QPushButton[secondary="true"]{{background:{C['bg2']};border:1px solid {C['bd']};color:{C['t1']};}}
QPushButton[secondary="true"]:hover{{background:{C['bg3']};border-color:{C['pu']};color:{C['t0']};}}
QPushButton[danger="true"]{{background:{C['re']};}}
QPushButton[danger="true"]:hover{{background:{C['re2']};}}
QPushButton[success="true"]{{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #059669,stop:1 #047857);}}

QLineEdit{{background:{C['bg1']};border:1.5px solid {C['bd']};border-radius:8px;
  padding:10px 14px;color:{C['t0']};font-size:13px;min-height:38px;
  selection-background-color:{C['pu']};}}
QLineEdit:focus{{border-color:{C['pu']};background:#0A1120;}}

QLabel{{background:transparent;color:{C['t0']};}}

QTabWidget::pane{{background:{C['bg2']};border:1px solid {C['bd']};
  border-radius:0 10px 10px 10px;top:-1px;}}
QTabBar::tab{{background:{C['bg1']};color:{C['t2']};padding:10px 22px;
  border:1px solid {C['bd']};border-bottom:none;border-radius:8px 8px 0 0;
  margin-right:3px;font-size:12px;font-weight:600;min-width:110px;}}
QTabBar::tab:selected{{background:{C['pu']};color:white;border-color:{C['pu']};}}
QTabBar::tab:hover:!selected{{background:{C['bg3']};color:{C['t0']};}}

QTableWidget{{background:{C['bg2']};border:1px solid {C['bd']};border-radius:10px;
  gridline-color:{C['bd']};color:{C['t0']};alternate-background-color:{C['bg1']};}}
QTableWidget::item{{padding:10px 8px;border:none;}}
QTableWidget::item:selected{{background:rgba(108,60,225,0.35);color:white;}}
QHeaderView::section{{background:{C['bg1']};color:{C['t2']};padding:10px 8px;
  border:none;border-bottom:2px solid {C['pu']};font-weight:700;
  font-size:11px;text-transform:uppercase;letter-spacing:0.8px;}}

QProgressBar{{background:{C['bg1']};border:none;border-radius:8px;
  text-align:center;color:white;font-weight:bold;height:22px;}}
QProgressBar::chunk{{border-radius:8px;
  background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {C['pu']},stop:1 {C['cy']});}}

QGroupBox{{border:1px solid {C['bd']};border-radius:10px;margin-top:14px;
  padding-top:6px;color:{C['t1']};}}
QGroupBox::title{{subcontrol-origin:margin;left:14px;padding:0 6px;
  color:{C['go']};font-weight:700;font-size:12px;}}

QComboBox{{background:{C['bg1']};border:1.5px solid {C['bd']};border-radius:8px;
  padding:8px 14px;color:{C['t0']};min-height:38px;}}
QComboBox:focus{{border-color:{C['pu']};}}
QComboBox QAbstractItemView{{background:{C['bg2']};border:1px solid {C['bd']};
  color:{C['t0']};selection-background-color:{C['pu']};}}

QMenu{{background:{C['bg2']};border:1px solid {C['bd']};border-radius:8px;
  padding:4px;color:{C['t0']};}}
QMenu::item{{padding:8px 20px;border-radius:6px;}}
QMenu::item:selected{{background:{C['pu']};}}

QMessageBox{{background:{C['bg1']};}}

QStatusBar{{background:{C['bg1']};color:{C['t2']};
  border-top:1px solid {C['bd']};font-size:11px;}}

QSlider::groove:horizontal{{background:{C['bg1']};height:6px;border-radius:3px;}}
QSlider::handle:horizontal{{background:{C['pu']};width:16px;height:16px;
  border-radius:8px;margin:-5px 0;}}
QSlider::sub-page:horizontal{{background:{C['pu']};border-radius:3px;}}
"""
