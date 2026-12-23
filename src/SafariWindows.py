import sys
import os
import json
import base64
import html
import ctypes
import sqlite3
import time
import uuid
import re
import threading
import shutil
import hashlib
import tempfile
from datetime import datetime, date, timedelta

from pathlib import Path
from urllib.parse import quote, urlparse, unquote
from ctypes import wintypes

# ==========================================
# WEBVIEW2 BACKEND
# ==========================================

os.environ["QT_WEBVIEW_PLUGIN"] = "webview2"

from qtwebview2 import QtWebViewWidget, NewWindowResponse
try:
    from qtwebview2 import DictJsBridge
except ImportError:
    DictJsBridge = None
from PySide6.QtCore import Qt, QUrl, QPoint, QRect, QByteArray, QSize, Signal, QTimer, QObject, QStandardPaths, QProcess, QBuffer, QIODevice
from PySide6.QtGui import (
    QKeySequence,
    QShortcut,
    QIcon,
    QPixmap,
    QPainter,
    QFont,
    QColor,
    QLinearGradient,
    QPen,
    QDesktopServices,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply, QNetworkCookie
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QTabWidget,
    QLineEdit,
    QPushButton,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QListWidget,
    QListWidgetItem,
    QAbstractItemView,
    QMessageBox,
    QFrame,
    QTabBar,
    QToolButton,
    QProgressBar,
    QComboBox,
    QCheckBox,
    QFileDialog,
    QStackedWidget,
)


# ==========================================
# PATHS AND DEFAULT BOOKMARKS
# ==========================================

PROJECT_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
APP_VERSION = "1.0.3"
# Public GitHub repository that hosts official SafariWindows Releases.
# Keep this owner/repository fixed in distributed builds.
GITHUB_REPOSITORY = "antoneremin247u-hue/SafariWindows-Updates"
UPDATE_ASSET_TEMPLATE = "SafariWindowsSetup_{version}_x64.exe"


def _merge_missing_data(source: Path, destination: Path):
    """Copy old profile files without overwriting anything already in the new profile."""
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir():
            _merge_missing_data(item, target)
        elif not target.exists():
            shutil.copy2(item, target)


if getattr(sys, "frozen", False):
    local_appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    DATA_DIR = local_appdata / "SafariWindows"
    legacy_data_dir = PROJECT_DIR / "data"
    migration_marker = DATA_DIR / ".legacy_profile_migrated_v1"
    if (
        legacy_data_dir.is_dir()
        and legacy_data_dir.resolve() != DATA_DIR.resolve()
        and not migration_marker.exists()
    ):
        try:
            _merge_missing_data(legacy_data_dir, DATA_DIR)
            migration_marker.write_text("completed", encoding="utf-8")
            print(f"[PROFILE] Migrated user data to: {DATA_DIR}")
        except OSError as migration_error:
            # Preserve access to the old profile if migration is blocked by permissions.
            print(f"[PROFILE] Migration failed; keeping legacy profile: {migration_error}")
            DATA_DIR = legacy_data_dir
else:
    # Development mode keeps using C:\SafariWindows\data.
    DATA_DIR = PROJECT_DIR / "data"

BOOKMARKS_FILE = DATA_DIR / "bookmarks.json"
HISTORY_DB_FILE = DATA_DIR / "history.db"
WEBVIEW2_DATA_DIR = DATA_DIR / "webview2_profile"
SETTINGS_FILE = DATA_DIR / "settings.json"
SESSION_FILE = DATA_DIR / "sessions.json"
PASSWORD_VAULT_FILE = DATA_DIR / "passwords.vault"

DEFAULT_SETTINGS = {
    "home_page": "",
    "start_page_background": "aurora",
    "start_page_custom_background": "",
    "search_engine": "google",
    "download_directory": "",
    "save_history": True,
    "clear_history_on_exit": False,
    "restore_previous_session": True,
    "confirm_close_with_multiple_tabs": True,
    "theme": "light",
    "offer_password_save": True,
    "offer_password_autofill": True,
}

START_PAGE_BACKGROUNDS = {
    "aurora": "Северное сияние",
    "ocean": "Океан",
    "sunset": "Закат",
    "graphite": "Графит",
    "minimal": "Минимализм",
    "custom": "Собственное изображение",
}

SEARCH_ENGINES = {
    "google": ("Google", "https://www.google.com/search?q={query}"),
    "yandex": ("Яндекс", "https://yandex.ru/search/?text={query}"),
    "bing": ("Bing", "https://www.bing.com/search?q={query}"),
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q={query}"),
}


# Current application theme. Dialog stylesheets are translated using this value.
ACTIVE_THEME = "light"

DARK_STYLE_COLOR_MAP = {
    "#FFFFFF": "#25262B", "#FCFDFF": "#25262B", "#F9FBFF": "#25262B",
    "#F8FAFD": "#25262B", "#F5F5F7": "#1B1C20", "#F2F2F5": "#222329",
    "#F2F2F7": "#2D2E34", "#F1F5FD": "#2C303A", "#F0F4FC": "#2B303B",
    "#F0F0F2": "#303137", "#EEF3FC": "#2B303B", "#EEF2FA": "#2B303B",
    "#EEF1F6": "#30323A", "#E9EEF8": "#303744", "#E9E9ED": "#303137",
    "#ECECF0": "#2C2D33", "#E8EFFB": "#303744", "#E8EEF9": "#303744",
    "#E8EDF5": "#333740", "#E7EDF8": "#303744", "#E5E9F0": "#383A43",
    "#E4E4E8": "#3A3B42", "#E3E9F4": "#343944", "#E3E3E7": "#35363D",
    "#E1E8F3": "#383B45", "#E1E6EF": "#3B3D46", "#E1E1E6": "#41434B",
    "#E0E7F2": "#383B45", "#E0E5ED": "#393B44", "#DFE8FA": "#303B50",
    "#DDE7F8": "#303B50", "#DDE2EA": "#42444D", "#DCE7F8": "#303B50",
    "#DCE7F7": "#303B50", "#D9E3F4": "#343E51", "#D8D8DE": "#45474F",
    "#D7D7DD": "#464850", "#D4D4DA": "#4A4C55", "#DEDEE3": "#42444D", "#E1E1E5": "#41434B", "#D2DFF2": "#354258",
    "#D1DBEE": "#354258", "#D1D1D6": "#50525B", "#DADAE0": "#41434B",
    "#DCDCE1": "#44464F", "#D1D1D6": "#50525B", "#CFCFD5": "#4A4C55",
    "#CAD7EC": "#39465C", "#C8DAF8": "#394D70", "#BFC0C6": "#5A5C65",
    "#B9CBE8": "#45536B", "#B9C9DF": "#45536B", "#B8C9E2": "#45536B",
    "#B8D5FF": "#345B8E", "#AFAFB7": "#666872", "#AEAEB2": "#777982",
    "#A2AABA": "#777D8B", "#A1A1A6": "#7C7E87", "#9FB6E4": "#596E98",
    "#98989D": "#92949C", "#8993A4": "#9298A5", "#8993A3": "#9298A5",
    "#8B94A4": "#969BA7", "#8A8A90": "#A0A1A8", "#88888E": "#A0A1A8",
    "#86868B": "#A0A1A8", "#7F899C": "#A0A8B8", "#788294": "#A0A8B8",
    "#77839A": "#A0A8B8", "#758198": "#A0A8B8", "#69768D": "#A0A8B8",
    "#68686E": "#A7A9B1", "#636366": "#B6B8C0", "#59677F": "#BEC4D0",
    "#586174": "#BEC4D0", "#586A88": "#BEC4D0", "#55565A": "#D0D1D7",
    "#4A4A50": "#C8CAD2", "#48484A": "#C8CAD2", "#414149": "#D6D7DC",
    "#3A3A3C": "#E0E1E6", "#303034": "#D5D6DC", "#303849": "#D4D7E0",
    "#30394A": "#D4D7E0", "#30394A": "#D4D7E0", "#2D3545": "#D8DAE1",
    "#2D3545": "#D8DAE1", "#273247": "#D8DAE1", "#1D1D1F": "#F1F2F5",
    "#EAF0FC": "#2A3850", "#EAF2FF": "#2A3850", "#DFE8FA": "#303B50",
    "#FFF3E2": "#473927", "#FFF0F0": "#472D31", "#FFF1F0": "#472D31",
    "#FFE6E4": "#523238", "#F2D0CD": "#64434A", "#FFF1F0": "#472D31",
    "#E3E9F4": "#343944", "#F0F4FC": "#2B303B", "#E9EEF8": "#303744",
}


def themed_stylesheet(stylesheet, theme=None):
    """Convert the browser's light Qt stylesheet palette to its dark equivalent."""
    selected = theme or ACTIVE_THEME
    if selected != "dark":
        return stylesheet

    # Keep explicit white foregrounds (for example, text on blue primary buttons).
    protected = []
    def protect_white_text(match):
        protected.append(match.group(0))
        return f"__SAFARI_WHITE_TEXT_{len(protected)-1}__"

    result = re.sub(
        r"(?i)(?<![a-zA-Z-])color\s*:\s*#FFFFFF\b",
        protect_white_text,
        stylesheet,
    )

    def replace_color(match):
        value = match.group(0).upper()
        return DARK_STYLE_COLOR_MAP.get(value, value)

    result = re.sub(r"#[0-9A-Fa-f]{6}\b", replace_color, result)
    for index, original in enumerate(protected):
        result = result.replace(f"__SAFARI_WHITE_TEXT_{index}__", original)

    # Native Qt controls that otherwise keep platform-default light surfaces.
    result += """

        QComboBox QAbstractItemView {
            background: #25262B;
            color: #F1F2F5;
            border: 1px solid #45474F;
            selection-background-color: #3A3B42;
            outline: none;
        }
        QCheckBox#SettingsCheck::indicator {
            background: #303137;
            border: 1px solid #5A5C65;
            border-radius: 4px;
        }
        QCheckBox#SettingsCheck::indicator:checked {
            background: #007AFF;
            border: 1px solid #007AFF;
        }
        QToolTip {
            background: #303137;
            color: #F1F2F5;
            border: 1px solid #50525B;
            padding: 4px 6px;
        }
    """
    return result

START_PAGE_URL = "https://safari-start.local/"

DEFAULT_BOOKMARKS = [
    {"title": "Google", "url": "https://www.google.com"},
    {"title": "YouTube", "url": "https://www.youtube.com"},
    {"title": "Steam", "url": "https://store.steampowered.com"},
    {"title": "Discord", "url": "https://discord.com"},
    {"title": "Wikipedia", "url": "https://www.wikipedia.org"},
    {"title": "GitHub", "url": "https://github.com"},
    {"title": "ChatGPT", "url": "https://chatgpt.com"},
    {"title": "Twitch", "url": "https://www.twitch.tv"},
]


# ==========================================
# HIGH-RESOLUTION VECTOR ICONS
# ==========================================

SVG_ICONS = {
    "back": '<path d="M19 12H5 M12 19l-7-7 7-7"/>',
    "forward": '<path d="M5 12h14 M12 5l7 7-7 7"/>',
    "reload": '<path d="M20 7v5h-5"/><path d="M19 12a7 7 0 1 1-2.05-4.95L20 12"/>',
    "home": '<path d="m3 10 9-7 9 7"/><path d="M5 9.5V21h14V9.5"/><path d="M9 21v-7h6v7"/>',
    "bookmark_add": '<path d="m12 3 2.75 5.58 6.16.9-4.46 4.35 1.05 6.14L12 17.07l-5.5 2.9 1.05-6.14-4.46-4.35 6.16-.9L12 3Z"/><path d="M19 3v5 M16.5 5.5h5"/>',
    "bookmark_manage": '<path d="m12 3 2.55 5.17 5.7.83-4.12 4.02.97 5.68L12 16.02l-5.1 2.68.97-5.68-4.12-4.02 5.7-.83L12 3Z"/><path d="M19 17v4 M17 19h4"/>',
    "new_tab": '<circle cx="12" cy="12" r="9"/><path d="M12 7v10 M7 12h10"/>',
    "edit": '<path d="m15 5 4 4"/><path d="M4 20l4.2-.9L19 8.3a2.12 2.12 0 0 0-3-3L5.2 16.1 4 20Z"/>',
    "delete": '<path d="M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v5 M14 11v5"/>',
    "add": '<path d="M12 5v14 M5 12h14"/>',
    "up": '<path d="m6 14 6-6 6 6"/>',
    "down": '<path d="m6 10 6 6 6-6"/>',
    "search": '<circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4.5 4.5"/>',
    "star": '<path d="m12 3 2.75 5.58 6.16.9-4.46 4.35 1.05 6.14L12 17.07l-5.5 2.9 1.05-6.14-4.46-4.35 6.16-.9L12 3Z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18 M12 3a15 15 0 0 1 0 18 M12 3a15 15 0 0 0 0 18"/>',
    "history": '<path d="M3 12a9 9 0 1 0 2.64-6.36L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
    "downloads": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    "compass": '<circle cx="12" cy="12" r="9.2"/><path d="m15.8 8.2-2.5 5.1-5.1 2.5 2.5-5.1 5.1-2.5Z"/><path d="M12 2.8v1.5 M12 19.7v1.5 M2.8 12h1.5 M19.7 12h1.5"/>',
    "grip": '<circle cx="8" cy="5" r="1"/><circle cx="16" cy="5" r="1"/><circle cx="8" cy="12" r="1"/><circle cx="16" cy="12" r="1"/><circle cx="8" cy="19" r="1"/><circle cx="16" cy="19" r="1"/>',
    "close": '<path d="M6 6l12 12 M18 6L6 18"/>',
    "sessions": '<rect x="3.5" y="4" width="13" height="15" rx="2"/><path d="M7 8h6 M7 11.5h6 M7 15h3"/><path d="M8 2.5h11a2 2 0 0 1 2 2v13"/>',
    "passwords": '<circle cx="8" cy="15.5" r="4"/><path d="m11 13 9-9 M16 8l2 2 M18 6l2 2"/>',
    "settings": '<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z"/><path d="m19.4 15 .1.1a1.7 1.7 0 1 1-2.4 2.4l-.1-.1a1.7 1.7 0 0 0-2.9 1.2v.3a1.7 1.7 0 1 1-3.4 0v-.2a1.7 1.7 0 0 0-2.9-1.2l-.1.1a1.7 1.7 0 1 1-2.4-2.4l.1-.1a1.7 1.7 0 0 0-1.2-2.9h-.3a1.7 1.7 0 1 1 0-3.4h.2a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a1.7 1.7 0 1 1 2.4-2.4l.1.1a1.7 1.7 0 0 0 2.9-1.2v-.3a1.7 1.7 0 1 1 3.4 0v.2a1.7 1.7 0 0 0 2.9 1.2l.1-.1a1.7 1.7 0 1 1 2.4 2.4l-.1.1a1.7 1.7 0 0 0 1.2 2.9h.3a1.7 1.7 0 1 1 0 3.4h-.2a1.7 1.7 0 0 0-1.2 2.9Z"/>',
}


def svg_icon(name, color="#414149", size=64):
    """Render a crisp SVG icon into a high-DPI QIcon."""
    path = SVG_ICONS.get(name)
    if not path:
        return QIcon()

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24">
        <g fill="none" stroke="{color}" stroke-width="1.8"
           stroke-linecap="round" stroke-linejoin="round">
           {path}
        </g>
    </svg>'''

    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)


def safari_compass_icon(size=64):
    """Render a distinctive two-tone Safari-inspired compass at high DPI."""
    svg = f'''
    <svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
      <defs>
        <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FFFFFF"/>
          <stop offset="1" stop-color="#B9CBE8"/>
        </linearGradient>
        <linearGradient id="face" x1="0" y1="0" x2="0.8" y2="1">
          <stop offset="0" stop-color="#F9FBFF"/>
          <stop offset="1" stop-color="#DCE7F7"/>
        </linearGradient>
        <linearGradient id="north" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#FF7A80"/>
          <stop offset="1" stop-color="#D94357"/>
        </linearGradient>
        <linearGradient id="south" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#77B9FF"/>
          <stop offset="1" stop-color="#386CBF"/>
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="30" fill="url(#rim)"/>
      <circle cx="32" cy="32" r="27.2" fill="url(#face)" stroke="#A9BCD9" stroke-width="1.1"/>
      <circle cx="32" cy="32" r="22.7" fill="none" stroke="#B7C7DE" stroke-width="0.8" opacity="0.8"/>
      <g stroke="#8EA2C0" stroke-width="1.4" stroke-linecap="round" opacity="0.8">
        <path d="M32 7.5v4 M32 52.5v4 M7.5 32h4 M52.5 32h4"/>
      </g>
      <path d="M45.2 15.2 35.4 35.3 15.2 45.2 25 25Z" fill="#7895BC" opacity="0.18"/>
      <path d="M45.2 15.2 35.4 35.3 25 25Z" fill="url(#north)"/>
      <path d="M45.2 15.2 35.4 35.3 15.2 45.2Z" fill="url(#south)"/>
      <circle cx="32" cy="32" r="3.4" fill="#FFFFFF" stroke="#8EA3C3" stroke-width="1"/>
      <circle cx="32" cy="32" r="1.25" fill="#5575AE"/>
    </svg>
    '''
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)


def bookmark_letter_icon(title, size=48):
    """Create a clean high-resolution fallback icon for a bookmark row."""
    palette = [
        ("#6488D8", "#344D91"),
        ("#D86B72", "#913E59"),
        ("#49A58C", "#246A66"),
        ("#A276D5", "#62449A"),
        ("#D39A52", "#95602C"),
        ("#668DA8", "#36576E"),
    ]
    seed = sum(ord(char) for char in title) if title else 0
    first, second = palette[seed % len(palette)]

    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2.0)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, QColor(first))
    gradient.setColorAt(1, QColor(second))

    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainterPath

    path = QPainterPath()
    path.addRoundedRect(QRectF(1, 1, size - 2, size - 2), 12, 12)
    painter.fillPath(path, gradient)

    painter.setPen(QColor("#FFFFFF"))
    font = QFont("Segoe UI", 17, QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.drawText(
        QRectF(1, 1, size - 2, size - 2),
        Qt.AlignmentFlag.AlignCenter,
        (title[:1] or "?").upper(),
    )

    painter.end()
    return QIcon(pixmap)


def normalize_bookmark_url(value):
    value = value.strip()
    if not value:
        return None

    if not value.startswith(("http://", "https://")):
        value = "https://" + value

    parsed = QUrl(value)
    if (
        not parsed.isValid()
        or parsed.scheme().lower() not in ("http", "https")
        or not parsed.host()
    ):
        return None

    return parsed.toString()


# ==========================================
# BROWSING HISTORY DATABASE
# ==========================================

class HistoryDatabase:
    """SQLite-backed visit history. Each operation uses a short-lived connection."""

    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(
            str(self.database_path),
            timeout=8.0,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 8000")
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS visits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    domain TEXT NOT NULL DEFAULT '',
                    visited_at REAL NOT NULL
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_visits_visited_at "
                "ON visits(visited_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_visits_url "
                "ON visits(url)"
            )

    def add_visit(self, url, title=""):
        parsed = QUrl(url)
        scheme = parsed.scheme().lower()
        domain = parsed.host().lower()

        if scheme not in ("http", "https") or not domain:
            return None

        if domain == "safari-start.local":
            return None

        clean_url = parsed.toString()
        clean_title = (title or "").strip() or domain
        now = time.time()

        with self._connect() as connection:
            # WebView2 may emit several notifications for the same completed
            # navigation. Collapse duplicates arriving within three seconds.
            previous = connection.execute(
                "SELECT id, visited_at FROM visits "
                "WHERE url = ? ORDER BY id DESC LIMIT 1",
                (clean_url,),
            ).fetchone()

            if previous and now - float(previous["visited_at"]) < 3.0:
                connection.execute(
                    "UPDATE visits SET title = ?, domain = ?, visited_at = ? "
                    "WHERE id = ?",
                    (clean_title, domain, now, int(previous["id"])),
                )
                visit_id = int(previous["id"])
            else:
                cursor = connection.execute(
                    "INSERT INTO visits(url, title, domain, visited_at) "
                    "VALUES (?, ?, ?, ?)",
                    (clean_url, clean_title, domain, now),
                )
                visit_id = int(cursor.lastrowid)

            # Keep the database bounded without affecting recent history.
            connection.execute("""
                DELETE FROM visits
                WHERE id NOT IN (
                    SELECT id FROM visits
                    ORDER BY visited_at DESC, id DESC
                    LIMIT 10000
                )
            """)

        return visit_id

    def update_latest_title(self, url, title):
        title = (title or "").strip()
        if not title:
            return

        with self._connect() as connection:
            connection.execute(
                "UPDATE visits SET title = ? WHERE id = ("
                "SELECT id FROM visits WHERE url = ? "
                "ORDER BY id DESC LIMIT 1)",
                (title, url),
            )

    def get_visits(self, query="", limit=10000):
        query = (query or "").strip()

        with self._connect() as connection:
            if query:
                pattern = f"%{query}%"
                rows = connection.execute(
                    "SELECT id, url, title, domain, visited_at FROM visits "
                    "WHERE title LIKE ? COLLATE NOCASE "
                    "OR url LIKE ? COLLATE NOCASE "
                    "OR domain LIKE ? COLLATE NOCASE "
                    "ORDER BY visited_at DESC, id DESC LIMIT ?",
                    (pattern, pattern, pattern, int(limit)),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT id, url, title, domain, visited_at FROM visits "
                    "ORDER BY visited_at DESC, id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()

        return [dict(row) for row in rows]

    def count(self):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM visits"
            ).fetchone()
            return int(row["total"] if row else 0)

    def delete_visit(self, visit_id):
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM visits WHERE id = ?",
                (int(visit_id),),
            )
            return cursor.rowcount > 0

    def clear(self):
        with self._connect() as connection:
            connection.execute("DELETE FROM visits")
            connection.execute("DELETE FROM sqlite_sequence WHERE name = 'visits'")


# ==========================================
# HISTORY DATE HELPERS
# ==========================================

_RUSSIAN_MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


def history_day_label(timestamp):
    visit_date = datetime.fromtimestamp(float(timestamp)).date()
    today = date.today()

    if visit_date == today:
        return "Сегодня"
    if visit_date == today - timedelta(days=1):
        return "Вчера"

    month = _RUSSIAN_MONTHS[visit_date.month - 1]
    return f"{visit_date.day} {month} {visit_date.year}"


def history_time_label(timestamp):
    return datetime.fromtimestamp(float(timestamp)).strftime("%H:%M")


class SessionStore:
    """Atomic JSON persistence for open, saved, and recently closed sessions."""

    def __init__(self, file_path):
        self.file_path = Path(file_path)

    @staticmethod
    def _valid_tabs(value):
        if not isinstance(value, list):
            return []
        result = []
        for item in value:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url:
                continue
            parsed = QUrl(url)
            if parsed.host().lower() == "safari-start.local":
                url = START_PAGE_URL
            elif parsed.scheme().lower() not in ("http", "https"):
                continue
            result.append({
                "url": url,
                "title": str(item.get("title") or "").strip()[:300],
            })
        return result

    @classmethod
    def _normalize_session(cls, item, recent=False):
        if not isinstance(item, dict):
            return None
        tabs = cls._valid_tabs(item.get("tabs"))
        if not tabs:
            return None
        session_id = str(item.get("id") or uuid.uuid4())
        now = datetime.now().isoformat(timespec="seconds")
        created_at = str(item.get("created_at") or now)
        try:
            active_index = int(item.get("active_index", 0) or 0)
        except (TypeError, ValueError):
            active_index = 0
        result = {
            "id": session_id,
            "name": str(item.get("name") or ("Недавняя сессия" if recent else "Моя сессия"))[:100],
            "created_at": created_at,
            "tabs": tabs,
            "active_index": max(0, min(active_index, len(tabs) - 1)),
        }
        if item.get("updated_at"):
            result["updated_at"] = str(item.get("updated_at"))
        return result

    def load(self):
        state = {
            "version": 1,
            "last_session": [],
            "last_session_clean": True,
            "saved_sessions": [],
            "recent_sessions": [],
        }
        if not self.file_path.exists():
            return state
        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return state
            state["last_session"] = self._valid_tabs(raw.get("last_session"))
            state["last_session_clean"] = bool(raw.get("last_session_clean", True))
            for key, is_recent in (("saved_sessions", False), ("recent_sessions", True)):
                items = raw.get(key, [])
                if isinstance(items, list):
                    normalized = [self._normalize_session(item, is_recent) for item in items]
                    state[key] = [item for item in normalized if item is not None]
            active = raw.get("last_active_index", 0)
            try:
                state["last_active_index"] = max(0, min(int(active), max(0, len(state["last_session"]) - 1)))
            except (TypeError, ValueError):
                state["last_active_index"] = 0
            state["version"] = 1
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            print("Session data loading error:", error)
        return state

    def save(self, state):
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            payload = dict(state or {})
            payload["version"] = 1
            temporary = self.file_path.with_suffix(self.file_path.suffix + ".tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=4), encoding="utf-8")
            temporary.replace(self.file_path)
            return True
        except (OSError, TypeError, ValueError) as error:
            print("Session data saving error:", error)
            return False




class TrafficLightButton(QPushButton):
    """Small, reliably circular macOS-style window control."""

    COLORS = {
        "close": ("#FF5F57", "#DF4B45"),
        "minimize": ("#FEBC2E", "#D99A16"),
        "maximize": ("#28C840", "#1EAA35"),
    }

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self._hovered = False
        self.setFixedSize(13, 13)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFlat(True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(1, 1, -1, -1)

        if not self.isEnabled():
            if ACTIVE_THEME == "dark":
                fill = QColor("#555760")
                border = QColor("#44464F")
            else:
                fill = QColor("#D1D1D6")
                border = QColor("#B8B8BE")
        else:
            fill_hex, border_hex = self.COLORS[self.kind]
            fill = QColor(fill_hex)
            border = QColor(border_hex)

        painter.setPen(QPen(border, 0.8))
        painter.setBrush(fill)
        painter.drawEllipse(rect)

        if self._hovered and self.isEnabled():
            painter.setPen(QPen(QColor(70, 45, 42, 205), 0.9,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            cx = rect.center().x()
            cy = rect.center().y()
            if self.kind == "close":
                painter.drawLine(QPoint(int(cx - 2), int(cy - 2)),
                                 QPoint(int(cx + 2), int(cy + 2)))
                painter.drawLine(QPoint(int(cx + 2), int(cy - 2)),
                                 QPoint(int(cx - 2), int(cy + 2)))
            elif self.kind == "minimize":
                painter.drawLine(QPoint(int(cx - 2.5), int(cy)),
                                 QPoint(int(cx + 2.5), int(cy)))
            else:
                painter.drawLine(QPoint(int(cx - 2), int(cy + 1)),
                                 QPoint(int(cx - 2), int(cy - 2)))
                painter.drawLine(QPoint(int(cx - 2), int(cy - 2)),
                                 QPoint(int(cx + 1), int(cy - 2)))
                painter.drawLine(QPoint(int(cx + 2), int(cy - 1)),
                                 QPoint(int(cx + 2), int(cy + 2)))
                painter.drawLine(QPoint(int(cx + 2), int(cy + 2)),
                                 QPoint(int(cx - 1), int(cy + 2)))
        painter.end()


# ==========================================
# CUSTOM MACOS-STYLE DIALOG FRAMEWORK
# ==========================================

class MacDialogTitleBar(QWidget):
    """Compact title bar used by all SafariWindows dialogs."""

    def __init__(self, dialog, title, allow_maximize=False):
        super().__init__(dialog)
        self.dialog = dialog
        self.allow_maximize = allow_maximize
        self.setObjectName("MacDialogTitleBar")
        self.setFixedHeight(44)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 15, 0)
        layout.setSpacing(8)

        self.close_btn = TrafficLightButton("close", self)
        self.minimize_btn = TrafficLightButton("minimize", self)
        self.maximize_btn = TrafficLightButton("maximize", self)

        self.close_btn.setObjectName("DialogCloseDot")
        self.minimize_btn.setObjectName("DialogMinimizeDot")
        self.maximize_btn.setObjectName("DialogMaximizeDot")

        for button in (self.close_btn, self.minimize_btn, self.maximize_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.close_btn.setToolTip("Закрыть")
        self.maximize_btn.setToolTip("Развернуть")

        self.close_btn.clicked.connect(dialog.reject)
        # Modal utility windows must not be minimized: doing so can leave the
        # parent browser blocked behind an inaccessible modal dialog.
        self.minimize_btn.setEnabled(False)
        self.minimize_btn.hide()
        self.maximize_btn.clicked.connect(dialog.toggle_maximize)
        self.maximize_btn.setEnabled(allow_maximize)
        self.maximize_btn.setVisible(allow_maximize)

        dots = QHBoxLayout()
        dots.setContentsMargins(0, 0, 0, 0)
        dots.setSpacing(7)
        dots.addWidget(self.close_btn)
        dots.addWidget(self.minimize_btn)
        dots.addWidget(self.maximize_btn)

        dots_widget = QWidget()
        dots.setContentsMargins(0, 0, 0, 0)
        dots_widget.setLayout(dots)
        dots_widget.setFixedSize(55, 18)
        layout.addWidget(dots_widget)
        layout.addStretch(1)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("MacDialogWindowTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        layout.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignCenter)

        layout.addStretch(1)
        spacer = QWidget()
        spacer.setFixedWidth(55)
        layout.addWidget(spacer)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.dialog.windowHandle()
            if handle:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.allow_maximize
        ):
            self.dialog.toggle_maximize()
        super().mouseDoubleClickEvent(event)


class MacDialog(QDialog):
    """Frameless dialog with Safari-style title bar and content surface."""

    def __init__(self, title, parent=None, allow_maximize=False):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self._dialog_maximized = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(7, 7, 7, 7)
        outer.setSpacing(0)

        self.surface = QFrame(self)
        self.surface.setObjectName("MacDialogSurface")
        outer.addWidget(self.surface)

        surface_layout = QVBoxLayout(self.surface)
        surface_layout.setContentsMargins(1, 1, 1, 1)
        surface_layout.setSpacing(0)

        self.dialog_title_bar = MacDialogTitleBar(
            self, title, allow_maximize=allow_maximize
        )
        surface_layout.addWidget(self.dialog_title_bar)

        self.content_layout = QVBoxLayout()
        self.content_layout.setContentsMargins(23, 20, 23, 20)
        self.content_layout.setSpacing(14)
        surface_layout.addLayout(self.content_layout, 1)

        self.setStyleSheet(DIALOG_STYLE)

    def setStyleSheet(self, styleSheet):
        # Apply the active browser theme to every dialog without duplicating
        # separate light/dark definitions for each dialog window.
        super().setStyleSheet(themed_stylesheet(styleSheet))

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
            self._dialog_maximized = False
        else:
            self.showMaximized()
            self._dialog_maximized = True


class SafariMessageDialog(MacDialog):
    """Small themed replacement for native Windows QMessageBox windows."""

    def __init__(self, title, message, kind="info", parent=None, confirm=False, accept_text="Удалить"):
        super().__init__(title, parent, allow_maximize=False)
        self.confirm_mode = confirm
        self.setMinimumWidth(390)
        self.setMaximumWidth(520)

        icon_names = {
            "info": ("globe", "#5577C8", "#EAF0FC"),
            "warning": ("bookmark_manage", "#B77A32", "#FFF3E2"),
            "error": ("delete", "#C45B62", "#FFF0F0"),
            "question": ("star", "#5577C8", "#EAF0FC"),
        }
        icon_name, icon_color, icon_bg = icon_names.get(
            kind, icon_names["info"]
        )

        row = QHBoxLayout()
        row.setSpacing(14)

        icon_box = QLabel()
        icon_box.setObjectName("MessageIcon")
        icon_box.setFixedSize(48, 48)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet(
            themed_stylesheet(f"background: {icon_bg}; border-radius: 15px;")
        )
        icon_box.setPixmap(
            svg_icon(icon_name, icon_color, 28).pixmap(28, 28)
        )
        row.addWidget(icon_box, 0, Qt.AlignmentFlag.AlignTop)

        text_label = QLabel(message)
        text_label.setObjectName("MessageText")
        text_label.setWordWrap(True)
        text_label.setMinimumWidth(270)
        row.addWidget(text_label, 1)
        self.content_layout.addLayout(row)

        footer = QHBoxLayout()
        footer.addStretch(1)

        if confirm:
            cancel_btn = QPushButton("Отмена")
            cancel_btn.setObjectName("SoftButton")
            cancel_btn.clicked.connect(self.reject)
            footer.addWidget(cancel_btn)

            accept_btn = QPushButton(accept_text)
            accept_btn.setObjectName("DangerButton")
            accept_btn.clicked.connect(self.accept)
            footer.addWidget(accept_btn)
        else:
            ok_btn = QPushButton("Понятно")
            ok_btn.setObjectName("PrimaryButton")
            ok_btn.clicked.connect(self.accept)
            footer.addWidget(ok_btn)

        self.content_layout.addLayout(footer)
        self.adjustSize()
        self.setFixedHeight(max(165, self.sizeHint().height()))


def show_safari_message(parent, title, message, kind="info"):
    dialog = SafariMessageDialog(title, message, kind, parent, confirm=False)
    dialog.exec()


def ask_safari_confirmation(parent, title, message, accept_text="Удалить"):
    dialog = SafariMessageDialog(
        title, message, "question", parent, confirm=True, accept_text=accept_text
    )
    return dialog.exec() == QDialog.DialogCode.Accepted


class UpdateAvailableDialog(MacDialog):
    """Release notes and explicit confirmation before downloading an update."""

    def __init__(self, release, parent=None):
        super().__init__("Доступно обновление", parent, allow_maximize=False)
        self.setMinimumWidth(520)
        self.resize(560, 410)
        self.setMaximumWidth(640)
        self.release_data = release

        title = QLabel(f"SafariWindows {release['version']} уже доступен")
        title.setObjectName("SettingsPageTitle")
        self.content_layout.addWidget(title)

        summary = QLabel(
            f"Установленная версия: {APP_VERSION}\n"
            f"Новая версия: {release['version']}\n"
            f"Размер установщика: {release['size'] / (1024 * 1024):.1f} МБ"
        )
        summary.setObjectName("SettingsHint")
        summary.setWordWrap(True)
        self.content_layout.addWidget(summary)

        notes_title = QLabel("Что нового")
        notes_title.setObjectName("SettingsFieldTitle")
        self.content_layout.addWidget(notes_title)

        notes = QLabel(release.get("body") or "Описание изменений для этой версии не опубликовано.")
        notes.setObjectName("SettingsHint")
        notes.setWordWrap(True)
        notes.setTextFormat(Qt.TextFormat.PlainText)
        notes.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        notes.setMinimumHeight(130)
        notes.setMaximumHeight(190)
        self.content_layout.addWidget(notes, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        later = QPushButton("Позже")
        later.setObjectName("SoftButton")
        later.clicked.connect(self.reject)
        install = QPushButton("Скачать и установить")
        install.setObjectName("PrimaryButton")
        install.clicked.connect(self.accept)
        footer.addWidget(later)
        footer.addWidget(install)
        self.content_layout.addLayout(footer)


class UpdateManager(QObject):
    """GitHub Releases updater with HTTPS download and SHA-256 verification."""

    statusChanged = Signal(str)
    progressChanged = Signal(int, int)

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.network = QNetworkAccessManager(self)
        self.status_text = "Проверка обновлений ещё не выполнялась."
        self._check_reply = None
        self._download_reply = None
        self._download_file = None
        self._download_path = None
        self._release = None

    def _set_status(self, message):
        self.status_text = str(message)
        self.statusChanged.emit(self.status_text)

    @staticmethod
    def _version_key(value):
        match = re.match(r"^[vV]?(\d+)\.(\d+)\.(\d+)", str(value or "").strip())
        if not match:
            return None
        return tuple(int(part) for part in match.groups())

    def check_for_updates(self):
        repository = str(GITHUB_REPOSITORY or "").strip().strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            message = (
                "GitHub Releases пока не подключён. Сначала создадим публичный "
                "репозиторий SafariWindows и укажем его адрес в конфигурации сборки."
            )
            self._set_status(message)
            show_safari_message(self.main_window, "Обновления не настроены", message, "info")
            return

        if self._check_reply is not None:
            self._set_status("Проверка обновлений уже выполняется…")
            return

        self._set_status("Проверяем наличие новой версии…")
        api_url = f"https://api.github.com/repos/{repository}/releases/latest"
        request = QNetworkRequest(QUrl(api_url))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", f"SafariWindows/{APP_VERSION}".encode("ascii"))
        request.setRawHeader(b"X-GitHub-Api-Version", b"2026-03-10")
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        self._check_reply = self.network.get(request)
        self._check_reply.finished.connect(
            lambda reply=self._check_reply: self._on_check_finished(reply)
        )

    def _on_check_finished(self, reply):
        self._check_reply = None
        try:
            status_code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise RuntimeError(reply.errorString() or "Не удалось связаться с GitHub.")
            if status_code and int(status_code) != 200:
                raise RuntimeError(f"GitHub вернул HTTP {status_code}.")

            try:
                release = json.loads(bytes(reply.readAll()).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise RuntimeError("GitHub вернул некорректные данные о релизе.") from error

            if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
                raise RuntimeError("Последний опубликованный стабильный релиз не найден.")

            tag = str(release.get("tag_name") or "").strip()
            version = tag.lstrip("vV")
            latest_key = self._version_key(version)
            current_key = self._version_key(APP_VERSION)
            if latest_key is None or current_key is None:
                raise RuntimeError("Не удалось определить номер версии релиза.")

            if latest_key <= current_key:
                self._set_status(f"Установлена актуальная версия SafariWindows {APP_VERSION}.")
                show_safari_message(
                    self.main_window,
                    "Обновления",
                    f"У вас установлена последняя версия SafariWindows — {APP_VERSION}.",
                    "info",
                )
                return

            expected_name = UPDATE_ASSET_TEMPLATE.format(version=version)
            assets = release.get("assets") or []
            asset = next(
                (item for item in assets if isinstance(item, dict) and item.get("name") == expected_name),
                None,
            )
            if not asset:
                raise RuntimeError(
                    f"В релизе {version} не найден установщик {expected_name}. "
                    "Проверь имя файла, загруженного в GitHub Release."
                )

            digest = str(asset.get("digest") or "").strip().lower()
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise RuntimeError(
                    "GitHub не предоставил SHA-256 для установщика. "
                    "Автоматическая установка остановлена ради безопасности."
                )

            download_url = str(asset.get("browser_download_url") or "")
            parsed_url = urlparse(download_url)
            if parsed_url.scheme != "https" or parsed_url.hostname != "github.com":
                raise RuntimeError("GitHub вернул недопустимый адрес установщика.")

            self._release = {
                "version": version,
                "name": str(release.get("name") or f"SafariWindows {version}"),
                "body": str(release.get("body") or "")[:5000],
                "html_url": str(release.get("html_url") or ""),
                "download_url": download_url,
                "asset_name": expected_name,
                "size": int(asset.get("size") or 0),
                "digest": digest.split(":", 1)[1],
            }
            self._set_status(f"Доступно обновление {version}.")

            dialog = UpdateAvailableDialog(self._release, self.main_window)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.download_update()

        except Exception as error:
            message = str(error)
            self._set_status(f"Не удалось проверить обновления: {message}")
            show_safari_message(self.main_window, "Ошибка проверки обновлений", message, "error")
        finally:
            reply.deleteLater()

    def download_update(self):
        if not self._release or self._download_reply is not None:
            return

        try:
            update_dir = Path(tempfile.gettempdir()) / "SafariWindowsUpdate"
            update_dir.mkdir(parents=True, exist_ok=True)
            self._download_path = update_dir / self._release["asset_name"]
            if self._download_path.exists():
                self._download_path.unlink()
            self._download_file = open(self._download_path, "wb")
        except OSError as error:
            self._set_status(f"Не удалось подготовить загрузку: {error}")
            show_safari_message(self.main_window, "Ошибка загрузки", str(error), "error")
            return

        self._set_status(f"Скачиваем SafariWindows {self._release['version']}…")
        request = QNetworkRequest(QUrl(self._release["download_url"]))
        request.setRawHeader(b"User-Agent", f"SafariWindows/{APP_VERSION}".encode("ascii"))
        request.setRawHeader(b"Accept", b"application/octet-stream")
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        self._download_reply = self.network.get(request)
        self._download_reply.readyRead.connect(self._write_download_data)
        self._download_reply.downloadProgress.connect(self._on_download_progress)
        self._download_reply.finished.connect(self._on_download_finished)

    def _write_download_data(self):
        if self._download_reply is None or self._download_file is None:
            return
        try:
            chunk = bytes(self._download_reply.readAll())
            if chunk:
                self._download_file.write(chunk)
                self._download_file.flush()
        except OSError as error:
            self._set_status(f"Ошибка записи установщика: {error}")
            self._download_reply.abort()

    def _on_download_progress(self, received, total):
        received = max(0, int(received))
        total = max(0, int(total))
        self.progressChanged.emit(received, total)
        if total > 0:
            percent = int(received * 100 / total)
            self._set_status(f"Скачиваем обновление: {percent}%")
        else:
            self._set_status(f"Скачано: {received / (1024 * 1024):.1f} МБ")

    def _on_download_finished(self):
        reply = self._download_reply
        error_message = ""
        try:
            self._write_download_data()
            self._download_reply = None
            status_code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError:
                raise RuntimeError(reply.errorString() or "Не удалось загрузить установщик.")
            if status_code and int(status_code) != 200:
                raise RuntimeError(f"Сервер загрузки вернул HTTP {status_code}.")

            if self._download_file is None:
                raise RuntimeError("Файл установщика не был открыт для записи.")
            self._download_file.flush()
            self._download_file.close()
            self._download_file = None

            if not self._download_path or not self._download_path.is_file():
                raise RuntimeError("Загруженный установщик не найден.")

            actual_size = self._download_path.stat().st_size
            expected_size = int(self._release.get("size") or 0)
            if expected_size and actual_size != expected_size:
                raise RuntimeError("Размер загруженного файла не совпадает с данными GitHub.")

            digest = hashlib.sha256()
            with open(self._download_path, "rb") as downloaded_file:
                for chunk in iter(lambda: downloaded_file.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest().lower() != self._release["digest"]:
                raise RuntimeError("Проверка SHA-256 не пройдена. Установщик не будет запущен.")

            self._set_status("Установщик загружен и проверен. Запускаем обновление…")
            if not getattr(sys, "frozen", False):
                show_safari_message(
                    self.main_window,
                    "Обновление загружено",
                    "Установщик скачан и проверен. Автоматический выход и запуск обновления "
                    "доступны в установленной EXE-версии браузера.\n\n"
                    f"Файл: {self._download_path}",
                    "info",
                )
                return

            installer_path = str(self._download_path)
            started = QProcess.startDetached(installer_path, [], str(self._download_path.parent))
            if not started:
                raise RuntimeError("Windows не смог запустить скачанный установщик.")
            # The updater must be able to close the browser without prompting.
            self.main_window._skip_close_confirmation = True
            QTimer.singleShot(350, self.main_window.close)

        except Exception as error:
            error_message = str(error)
            self._set_status(f"Обновление не установлено: {error_message}")
            show_safari_message(self.main_window, "Не удалось установить обновление", error_message, "error")
            if self._download_path:
                try:
                    self._download_path.unlink(missing_ok=True)
                except OSError:
                    pass
        finally:
            self._download_reply = None
            if self._download_file is not None:
                try:
                    self._download_file.close()
                except OSError:
                    pass
                self._download_file = None
            reply.deleteLater()


# ==========================================
# BOOKMARK EDITOR DIALOG
# ==========================================

class BookmarkEditorDialog(MacDialog):

    def __init__(self, title="", url="", parent=None):
        super().__init__("Добавить сайт в избранное", parent)
        self.setMinimumWidth(485)
        self.resize(500, 340)
        self.setFixedHeight(340)

        root = self.content_layout
        root.setContentsMargins(24, 20, 24, 21)
        root.setSpacing(17)

        hero = QFrame()
        hero.setObjectName("EditorHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(14, 12, 14, 12)
        hero_layout.setSpacing(13)

        hero_icon = QLabel()
        hero_icon.setObjectName("EditorHeroIcon")
        hero_icon.setFixedSize(43, 43)
        hero_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_icon.setPixmap(
            svg_icon("bookmark_add", "#5577C8", 29).pixmap(29, 29)
        )
        hero_layout.addWidget(hero_icon)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(3)

        heading = QLabel("Сохранить сайт")
        heading.setObjectName("DialogHeading")
        subtitle = QLabel("Этот сайт появится на стартовой странице.")
        subtitle.setObjectName("DialogSubtitle")
        hero_text.addWidget(heading)
        hero_text.addWidget(subtitle)
        hero_layout.addLayout(hero_text, 1)
        root.addWidget(hero)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.title_input = QLineEdit(title)
        self.url_input = QLineEdit(url)
        self.title_input.setPlaceholderText("Например, YouTube")
        self.url_input.setPlaceholderText("https://youtube.com")
        self.title_input.setClearButtonEnabled(True)
        self.url_input.setClearButtonEnabled(True)

        form.addRow("Название", self.title_input)
        form.addRow("Адрес сайта", self.url_input)
        root.addLayout(form)

        footer = QHBoxLayout()
        footer.addStretch(1)

        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("SoftButton")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Сохранить")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.accept)
        save_btn.setDefault(True)

        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        root.addLayout(footer)

        self.setStyleSheet(DIALOG_STYLE + EDITOR_STYLE)

    def accept(self):
        title = self.title_input.text().strip()
        url = normalize_bookmark_url(self.url_input.text())

        if not title:
            show_safari_message(
                self, "Не указано название", "Введите название сайта.", "warning"
            )
            self.title_input.setFocus()
            return

        if not url:
            show_safari_message(
                self,
                "Некорректный адрес",
                "Введите корректный адрес сайта. Поддерживаются HTTP и HTTPS.",
                "warning",
            )
            self.url_input.setFocus()
            return

        self.normalized_url = url
        super().accept()

    def get_bookmark(self):
        return {
            "title": self.title_input.text().strip(),
            "url": self.normalized_url,
        }


# ==========================================
# BOOKMARK MANAGER DIALOG
# ==========================================

class BookmarkManagerDialog(MacDialog):

    def __init__(self, bookmarks, current_bookmark=None, parent=None):
        super().__init__("Управление избранным", parent, allow_maximize=True)
        self.resize(790, 625)
        self.setMinimumSize(660, 520)
        self.setMaximumSize(1100, 900)

        self.original_bookmarks = [dict(item) for item in bookmarks]
        self.current_bookmark = current_bookmark

        root = self.content_layout
        root.setContentsMargins(23, 19, 23, 20)
        root.setSpacing(13)

        # Header card
        header = QFrame()
        header.setObjectName("ManagerHero")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(15, 12, 15, 12)
        header_layout.setSpacing(13)

        header_icon = QLabel()
        header_icon.setObjectName("ManagerHeaderIcon")
        header_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_icon.setFixedSize(48, 48)
        header_icon.setPixmap(
            svg_icon("bookmark_manage", "#FFFFFF", 31).pixmap(31, 31)
        )
        header_layout.addWidget(header_icon)

        header_text = QVBoxLayout()
        header_text.setSpacing(3)

        heading = QLabel("Ваши любимые сайты")
        heading.setObjectName("ManagerHeading")
        subtitle = QLabel(
            "Добавляйте сайты, меняйте названия и настраивайте порядок плиток."
        )
        subtitle.setObjectName("ManagerSubtitle")
        subtitle.setWordWrap(True)
        header_text.addWidget(heading)
        header_text.addWidget(subtitle)
        header_layout.addLayout(header_text, 1)

        self.count_label = QLabel()
        self.count_label.setObjectName("CountPill")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(
            self.count_label, 0, Qt.AlignmentFlag.AlignVCenter
        )
        root.addWidget(header)

        # Search box
        search_shell = QFrame()
        search_shell.setObjectName("SearchShell")
        search_layout = QHBoxLayout(search_shell)
        search_layout.setContentsMargins(12, 2, 12, 2)
        search_layout.setSpacing(9)

        search_icon = QLabel()
        search_icon.setPixmap(
            svg_icon("search", "#7F899C", 22).pixmap(22, 22)
        )
        search_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("BookmarkSearch")
        self.search_input.setPlaceholderText("Поиск по названию или адресу сайта…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.apply_filter)
        search_layout.addWidget(self.search_input, 1)
        root.addWidget(search_shell)

        # Bookmark list
        self.bookmark_list = QListWidget()
        self.bookmark_list.setObjectName("BookmarkList")
        self.bookmark_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.bookmark_list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self.bookmark_list.setDragEnabled(True)
        self.bookmark_list.setAcceptDrops(True)
        self.bookmark_list.setDropIndicatorShown(True)
        self.bookmark_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.bookmark_list.setSpacing(6)
        self.bookmark_list.setIconSize(QSize(44, 44))
        self.bookmark_list.setUniformItemSizes(True)
        self.bookmark_list.itemDoubleClicked.connect(
            lambda item: self.edit_bookmark()
        )
        self.bookmark_list.model().rowsMoved.connect(self.update_count)
        self.bookmark_list.itemSelectionChanged.connect(self.update_action_state)
        root.addWidget(self.bookmark_list, 1)

        # Primary add actions
        add_row = QHBoxLayout()
        add_row.setSpacing(9)

        self.add_current_btn = self.make_action_button(
            "Добавить текущую страницу", "add", primary=False
        )
        self.add_manual_btn = self.make_action_button(
            "Добавить сайт", "bookmark_add", primary=True
        )

        self.add_current_btn.setEnabled(current_bookmark is not None)
        self.add_current_btn.clicked.connect(self.add_current_bookmark)
        self.add_manual_btn.clicked.connect(self.add_manual_bookmark)

        add_row.addWidget(self.add_current_btn)
        add_row.addWidget(self.add_manual_btn)
        add_row.addStretch(1)
        root.addLayout(add_row)

        # Selected item actions
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)

        self.move_up_btn = self.make_icon_button("up", "Переместить вверх")
        self.move_down_btn = self.make_icon_button("down", "Переместить вниз")
        self.edit_btn = self.make_action_button("Изменить", "edit")
        self.delete_btn = self.make_action_button(
            "Удалить", "delete", danger=True
        )

        self.move_up_btn.clicked.connect(lambda: self.move_bookmark(-1))
        self.move_down_btn.clicked.connect(lambda: self.move_bookmark(1))
        self.edit_btn.clicked.connect(self.edit_bookmark)
        self.delete_btn.clicked.connect(self.delete_bookmark)

        tools_row.addWidget(self.move_up_btn)
        tools_row.addWidget(self.move_down_btn)
        tools_row.addSpacing(3)
        tools_row.addWidget(self.edit_btn)
        tools_row.addWidget(self.delete_btn)
        tools_row.addStretch(1)

        hint = QLabel("Перетаскивайте карточки, чтобы изменить порядок")
        hint.setObjectName("ManagerHint")
        tools_row.addWidget(hint)
        root.addLayout(tools_row)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch(1)

        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("SoftButton")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Сохранить изменения")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.accept)
        save_btn.setDefault(True)

        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        root.addLayout(footer)

        self.setStyleSheet(DIALOG_STYLE + MANAGER_STYLE)
        self.refresh_list()

    def make_action_button(self, text, icon_name, primary=False, danger=False):
        button = QPushButton(text)
        if danger:
            object_name = "DangerButton"
            icon_color = "#BB5964"
        elif primary:
            object_name = "SoftPrimaryButton"
            icon_color = "#4C6EAF"
        else:
            object_name = "SoftButton"
            icon_color = "#59677F"

        button.setObjectName(object_name)
        button.setIcon(svg_icon(icon_name, icon_color, 48))
        button.setIconSize(QSize(17, 17))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def make_icon_button(self, icon_name, tooltip):
        button = QPushButton()
        button.setObjectName("SmallIconButton")
        button.setIcon(svg_icon(icon_name, "#586174", 48))
        button.setIconSize(QSize(18, 18))
        button.setFixedSize(35, 35)
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def refresh_list(self, selected_row=0):
        self.bookmark_list.clear()

        for bookmark in self.original_bookmarks:
            title = bookmark.get("title", "Без названия")
            url = bookmark.get("url", "")

            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, dict(bookmark))
            item.setIcon(bookmark_letter_icon(title, 52))
            item.setSizeHint(QSize(0, 70))
            item.setToolTip(f"{title}\n{url}")
            self.bookmark_list.addItem(item)

            row = QWidget()
            row.setObjectName("BookmarkRow")
            row.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 7, 13, 7)
            row_layout.setSpacing(13)

            icon_label = QLabel()
            icon_label.setObjectName("BookmarkRowIcon")
            icon_label.setPixmap(
                bookmark_letter_icon(title, 52).pixmap(42, 42)
            )
            icon_label.setFixedSize(42, 42)
            row_layout.addWidget(icon_label)

            text_layout = QVBoxLayout()
            text_layout.setContentsMargins(0, 0, 0, 0)
            text_layout.setSpacing(4)

            title_label = QLabel(title)
            title_label.setObjectName("BookmarkRowTitle")
            title_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.NoTextInteraction
            )

            url_label = QLabel(url)
            url_label.setObjectName("BookmarkRowUrl")
            url_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.NoTextInteraction
            )

            text_layout.addWidget(title_label)
            text_layout.addWidget(url_label)
            row_layout.addLayout(text_layout, 1)

            drag_hint = QLabel()
            drag_hint.setObjectName("DragHandle")
            drag_hint.setPixmap(
                svg_icon("grip", "#A2AABA", 25).pixmap(18, 18)
            )
            row_layout.addWidget(drag_hint)

            self.bookmark_list.setItemWidget(item, row)

        if self.bookmark_list.count():
            self.bookmark_list.setCurrentRow(
                min(max(selected_row, 0), self.bookmark_list.count() - 1)
            )

        self.update_count()
        self.apply_filter(self.search_input.text())
        self.update_action_state()

    def update_count(self, *args):
        count = self.bookmark_list.count()
        if count == 1:
            text = "1 сайт"
        elif 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
            text = f"{count} сайта"
        else:
            text = f"{count} сайтов"
        self.count_label.setText(text)

    def update_action_state(self):
        has_selection = self.bookmark_list.currentRow() >= 0
        filtered = bool(self.search_input.text().strip())
        self.edit_btn.setEnabled(has_selection)
        self.delete_btn.setEnabled(has_selection)
        self.move_up_btn.setEnabled(has_selection and not filtered)
        self.move_down_btn.setEnabled(has_selection and not filtered)

    def apply_filter(self, text):
        query = text.strip().lower()
        has_filter = bool(query)

        self.bookmark_list.setDragEnabled(not has_filter)

        for index in range(self.bookmark_list.count()):
            item = self.bookmark_list.item(index)
            bookmark = item.data(Qt.ItemDataRole.UserRole) or {}
            searchable = (
                str(bookmark.get("title", "")) + " " +
                str(bookmark.get("url", ""))
            ).lower()
            item.setHidden(query not in searchable)

        self.update_action_state()

    def get_bookmarks(self):
        result = []
        for index in range(self.bookmark_list.count()):
            item = self.bookmark_list.item(index)
            bookmark = item.data(Qt.ItemDataRole.UserRole)
            if bookmark:
                result.append(dict(bookmark))
        return result

    def is_duplicate(self, url, excluded_row=-1):
        normalized = url.rstrip("/").lower()

        for index in range(self.bookmark_list.count()):
            if index == excluded_row:
                continue

            bookmark = self.bookmark_list.item(index).data(
                Qt.ItemDataRole.UserRole
            )

            if bookmark and bookmark["url"].rstrip("/").lower() == normalized:
                return True

        return False

    def add_current_bookmark(self):
        if not self.current_bookmark:
            return

        editor = BookmarkEditorDialog(
            self.current_bookmark["title"],
            self.current_bookmark["url"],
            self,
        )

        if editor.exec() != QDialog.DialogCode.Accepted:
            return

        bookmark = editor.get_bookmark()

        if self.is_duplicate(bookmark["url"]):
            show_safari_message(
                self, "Сайт уже добавлен",
                "Этот сайт уже находится в избранном.", "info"
            )
            return

        self.original_bookmarks = self.get_bookmarks()
        self.original_bookmarks.append(bookmark)
        self.refresh_list(len(self.original_bookmarks) - 1)

    def add_manual_bookmark(self):
        editor = BookmarkEditorDialog(parent=self)

        if editor.exec() != QDialog.DialogCode.Accepted:
            return

        bookmark = editor.get_bookmark()

        if self.is_duplicate(bookmark["url"]):
            show_safari_message(
                self, "Сайт уже добавлен",
                "Этот сайт уже находится в избранном.", "info"
            )
            return

        self.original_bookmarks = self.get_bookmarks()
        self.original_bookmarks.append(bookmark)
        self.refresh_list(len(self.original_bookmarks) - 1)

    def edit_bookmark(self):
        row = self.bookmark_list.currentRow()
        if row < 0:
            return

        item = self.bookmark_list.item(row)
        bookmark = item.data(Qt.ItemDataRole.UserRole)

        editor = BookmarkEditorDialog(
            bookmark["title"], bookmark["url"], self
        )

        if editor.exec() != QDialog.DialogCode.Accepted:
            return

        updated = editor.get_bookmark()

        if self.is_duplicate(updated["url"], row):
            show_safari_message(
                self, "Адрес уже используется",
                "Другой сайт с таким адресом уже существует.", "warning"
            )
            return

        self.original_bookmarks = self.get_bookmarks()
        self.original_bookmarks[row] = updated
        self.refresh_list(row)

    def delete_bookmark(self):
        row = self.bookmark_list.currentRow()
        if row < 0:
            return

        if not ask_safari_confirmation(
            self,
            "Удалить сайт из избранного?",
            "Выбранный сайт будет удалён со стартовой страницы."
        ):
            return

        self.original_bookmarks = self.get_bookmarks()
        self.original_bookmarks.pop(row)
        self.refresh_list(min(row, len(self.original_bookmarks) - 1))

    def move_bookmark(self, direction):
        row = self.bookmark_list.currentRow()
        if row < 0 or self.search_input.text().strip():
            return

        new_row = row + direction
        if not (0 <= new_row < self.bookmark_list.count()):
            return

        item = self.bookmark_list.takeItem(row)
        self.bookmark_list.insertItem(new_row, item)
        self.bookmark_list.setCurrentRow(new_row)
        self.original_bookmarks = self.get_bookmarks()
        self.update_action_state()

    def accept(self):
        if self.search_input.text().strip():
            self.search_input.clear()
        self.original_bookmarks = self.get_bookmarks()
        super().accept()


DIALOG_STYLE = """
QDialog {
    background: transparent;
    color: #1D1D1F;
    font-family: "Segoe UI";
}
QFrame#MacDialogSurface {
    background: #F5F5F7;
    border: 1px solid #D8D8DE;
    border-radius: 14px;
}
QWidget#MacDialogTitleBar {
    background: #F2F2F5;
    border: none;
    border-top-left-radius: 13px;
    border-top-right-radius: 13px;
    border-bottom: 1px solid #DEDEE3;
}
QLabel#MacDialogWindowTitle {
    color: #3A3A3C;
    font-size: 12px;
    font-weight: 600;
}
QLabel#DialogHeading {
    color: #1D1D1F;
    font-size: 17px;
    font-weight: 700;
}
QLabel#DialogSubtitle {
    color: #77777D;
    font-size: 11px;
}
QLabel#MessageText {
    color: #48484A;
    font-size: 12px;
    line-height: 1.45;
}
QFormLayout QLabel {
    color: #636366;
    font-size: 11px;
    font-weight: 600;
}
QLineEdit {
    min-height: 21px;
    padding: 8px 11px;
    border: 1px solid #D1D1D6;
    border-radius: 8px;
    background: #FFFFFF;
    color: #1D1D1F;
    selection-background-color: #B8D5FF;
}
QLineEdit:focus {
    border: 1px solid #007AFF;
    background: #FFFFFF;
}
QPushButton {
    min-height: 18px;
    padding: 7px 13px;
    border: 1px solid #D1D1D6;
    border-radius: 8px;
    background: #FFFFFF;
    color: #3A3A3C;
    font-size: 11px;
    font-weight: 600;
}
QPushButton:hover {
    background: #F0F0F2;
    border-color: #BFC0C6;
}
QPushButton:disabled {
    color: #A1A1A6;
    background: #F0F0F2;
    border-color: #E1E1E5;
}
QPushButton#PrimaryButton {
    background: #007AFF;
    border: 1px solid #007AFF;
    color: white;
    padding-left: 17px;
    padding-right: 17px;
}
QPushButton#PrimaryButton:hover { background: #006BE6; border-color: #006BE6; }
QPushButton#SoftButton { background: #FFFFFF; color: #3A3A3C; }
QPushButton#SoftButton:hover { background: #F0F0F2; }
QPushButton#DangerButton {
    background: #FFF1F0;
    border-color: #F2D0CD;
    color: #D93025;
}
QPushButton#DangerButton:hover { background: #FFE6E4; }
QPushButton#DialogCloseDot,
QPushButton#DialogMinimizeDot,
QPushButton#DialogMaximizeDot {
    min-width: 13px;
    max-width: 13px;
    min-height: 13px;
    max-height: 13px;
    padding: 0;
    margin: 0;
    border: none;
    background: transparent;
}
"""

EDITOR_STYLE = """
QFrame#EditorHero {
    background: #EEF2FA;
    border: 1px solid #E3E9F4;
    border-radius: 13px;
}
QLabel#EditorHeroIcon {
    background: #DFE8FA;
    border-radius: 13px;
}
"""

MANAGER_STYLE = """
QFrame#ManagerHero {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #F0F4FC, stop:1 #E9EEF8);
    border: 1px solid #E1E8F3;
    border-radius: 14px;
}
QLabel#ManagerHeaderIcon {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #6689D1, stop:1 #405F9F);
    border-radius: 15px;
}
QLabel#ManagerHeading {
    color: #273247;
    font-size: 18px;
    font-weight: 700;
}
QLabel#ManagerSubtitle {
    color: #7A8496;
    font-size: 11px;
}
QLabel#CountPill {
    background: #DDE7F8;
    color: #4C6799;
    border: 1px solid #D2DFF2;
    border-radius: 11px;
    padding: 6px 11px;
    font-size: 11px;
    font-weight: 700;
    min-width: 74px;
}
QFrame#SearchShell {
    background: #FFFFFF;
    border: 1px solid #E0E5ED;
    border-radius: 11px;
}
QLineEdit#BookmarkSearch {
    min-height: 23px;
    padding: 8px 5px;
    border: none;
    background: transparent;
    color: #303849;
}
QLineEdit#BookmarkSearch:focus { border: none; background: transparent; }
QListWidget#BookmarkList {
    background: #EEF1F6;
    border: 1px solid #E0E5ED;
    border-radius: 14px;
    padding: 7px;
    outline: none;
}
QListWidget#BookmarkList::item {
    background: #FFFFFF;
    border: 1px solid #E5E9F0;
    border-radius: 11px;
    margin: 2px 1px;
}
QListWidget#BookmarkList::item:hover { background: #F9FBFF; border-color: #D1DBEE; }
QListWidget#BookmarkList::item:selected {
    background: #F1F5FD;
    border: 1px solid #9FB6E4;
}
QLabel#BookmarkRowTitle {
    color: #2D3545;
    font-size: 12px;
    font-weight: 700;
}
QLabel#BookmarkRowUrl {
    color: #8892A2;
    font-size: 10px;
}
QLabel#ManagerHint {
    color: #8B94A4;
    font-size: 10px;
}
QPushButton#SoftPrimaryButton {
    background: #E8EFFB;
    color: #4569A9;
    border-color: #D9E3F4;
}
QPushButton#SoftPrimaryButton:hover { background: #DCE7F8; }
QPushButton#SmallIconButton {
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    padding: 0;
    background: #FFFFFF;
    border: 1px solid #E0E5ED;
    border-radius: 10px;
}
QPushButton#SmallIconButton:hover { background: #EAF0FC; border-color: #CAD7EC; }
"""


HISTORY_STYLE = """
QFrame#HistoryHero {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #EEF3FC, stop:1 #E7EDF8);
    border: 1px solid #E0E7F2;
    border-radius: 14px;
}
QLabel#HistoryHeroIcon {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #6689D1, stop:1 #405F9F);
    border-radius: 15px;
}
QLabel#HistoryHeading {
    color: #273247;
    font-size: 18px;
    font-weight: 700;
}
QLabel#HistorySubtitle {
    color: #7A8496;
    font-size: 11px;
}
QLabel#HistoryCount {
    background: #DDE7F8;
    color: #4C6799;
    border: 1px solid #D2DFF2;
    border-radius: 11px;
    padding: 6px 11px;
    font-size: 11px;
    font-weight: 700;
    min-width: 74px;
}
QFrame#HistorySearchShell {
    background: #FFFFFF;
    border: 1px solid #E0E5ED;
    border-radius: 11px;
}
QLineEdit#HistorySearch {
    min-height: 23px;
    padding: 8px 5px;
    border: none;
    background: transparent;
    color: #303849;
}
QLineEdit#HistorySearch:focus {
    border: none;
    background: transparent;
}
QListWidget#HistoryList {
    background: #EEF1F6;
    border: 1px solid #E0E5ED;
    border-radius: 14px;
    padding: 7px;
    outline: none;
}
QListWidget#HistoryList::item {
    background: #FFFFFF;
    border: 1px solid #E5E9F0;
    border-radius: 11px;
    margin: 2px 1px;
}
QListWidget#HistoryList::item:hover {
    background: #F9FBFF;
    border-color: #D1DBEE;
}
QListWidget#HistoryList::item:selected {
    background: #F1F5FD;
    border: 1px solid #9FB6E4;
}
QLabel#HistoryRowTitle {
    color: #2D3545;
    font-size: 12px;
    font-weight: 700;
}
QLabel#HistoryRowUrl {
    color: #8892A2;
    font-size: 10px;
}
QLabel#HistoryRowTime {
    color: #77839A;
    font-size: 10px;
    font-weight: 650;
}
QLabel#HistorySectionLabel {
    color: #69768D;
    font-size: 10px;
    font-weight: 750;
    letter-spacing: 1px;
    padding: 8px 5px 3px 5px;
}
QLabel#HistoryEmpty {
    color: #8993A4;
    font-size: 12px;
    padding: 25px;
}
"""


class HistoryDialog(MacDialog):
    """Safari-style history window with search, grouping and visit actions."""

    openRequested = Signal(str)

    def __init__(self, history_store, parent=None):
        super().__init__("История посещений", parent, allow_maximize=True)
        self.history_store = history_store
        self.resize(830, 650)
        self.setMinimumSize(680, 500)
        self.setMaximumSize(1200, 950)

        root = self.content_layout
        root.setContentsMargins(23, 19, 23, 20)
        root.setSpacing(13)

        # Header
        header = QFrame()
        header.setObjectName("HistoryHero")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(15, 12, 15, 12)
        header_layout.setSpacing(13)

        icon_label = QLabel()
        icon_label.setObjectName("HistoryHeroIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setFixedSize(48, 48)
        icon_label.setPixmap(
            svg_icon("history", "#FFFFFF", 31).pixmap(31, 31)
        )
        header_layout.addWidget(icon_label)

        heading_layout = QVBoxLayout()
        heading_layout.setSpacing(3)
        heading = QLabel("Недавно открытые страницы")
        heading.setObjectName("HistoryHeading")
        subtitle = QLabel("История посещений хранится локально на этом компьютере.")
        subtitle.setObjectName("HistorySubtitle")
        subtitle.setWordWrap(True)
        heading_layout.addWidget(heading)
        heading_layout.addWidget(subtitle)
        header_layout.addLayout(heading_layout, 1)

        self.count_label = QLabel()
        self.count_label.setObjectName("HistoryCount")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(header)

        # Search
        search_shell = QFrame()
        search_shell.setObjectName("HistorySearchShell")
        search_layout = QHBoxLayout(search_shell)
        search_layout.setContentsMargins(12, 2, 12, 2)
        search_layout.setSpacing(9)

        search_icon = QLabel()
        search_icon.setPixmap(
            svg_icon("search", "#7F899C", 22).pixmap(22, 22)
        )
        search_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("HistorySearch")
        self.search_input.setPlaceholderText("Поиск по названию или адресу сайта…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.refresh_list)
        search_layout.addWidget(self.search_input, 1)
        root.addWidget(search_shell)

        # History entries
        self.history_list = QListWidget()
        self.history_list.setObjectName("HistoryList")
        self.history_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.history_list.setSpacing(4)
        self.history_list.setIconSize(QSize(42, 42))
        self.history_list.itemSelectionChanged.connect(self.update_actions)
        self.history_list.itemDoubleClicked.connect(
            lambda item: self.open_selected()
        )
        root.addWidget(self.history_list, 1)

        # Actions
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.open_btn = self.make_action_button("Открыть страницу", "globe", primary=True)
        self.delete_btn = self.make_action_button("Удалить запись", "delete", danger=True)
        self.clear_btn = self.make_action_button("Очистить историю", "close", danger=True)

        self.open_btn.clicked.connect(self.open_selected)
        self.delete_btn.clicked.connect(self.delete_selected)
        self.clear_btn.clicked.connect(self.clear_history)

        actions.addWidget(self.open_btn)
        actions.addWidget(self.delete_btn)
        actions.addStretch(1)
        actions.addWidget(self.clear_btn)
        root.addLayout(actions)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch(1)
        done_btn = QPushButton("Готово")
        done_btn.setObjectName("PrimaryButton")
        done_btn.clicked.connect(self.accept)
        done_btn.setDefault(True)
        footer.addWidget(done_btn)
        root.addLayout(footer)

        self.setStyleSheet(DIALOG_STYLE + HISTORY_STYLE)
        self.refresh_list()
        self.update_actions()

    def make_action_button(self, text, icon_name, primary=False, danger=False):
        button = QPushButton(text)
        button.setIcon(svg_icon(icon_name, "#BB5964" if danger else "#4C6EAF", 48))
        button.setIconSize(QSize(16, 16))
        button.setCursor(Qt.CursorShape.PointingHandCursor)

        if danger:
            button.setObjectName("DangerButton")
        elif primary:
            button.setObjectName("SoftPrimaryButton")
        else:
            button.setObjectName("SoftButton")
        return button

    def refresh_list(self, *_):
        query = self.search_input.text().strip()
        records = self.history_store.get_visits(query=query)
        self.history_list.clear()

        if not records:
            empty_item = QListWidgetItem()
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            empty_item.setSizeHint(QSize(0, 100))
            self.history_list.addItem(empty_item)

            empty = QLabel(
                "История пока пуста." if not query else "По вашему запросу ничего не найдено."
            )
            empty.setObjectName("HistoryEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.history_list.setItemWidget(empty_item, empty)
            self.count_label.setText("0 записей")
            self.update_actions()
            return

        previous_group = None

        for record in records:
            group = history_day_label(record["visited_at"])

            if group != previous_group:
                group_item = QListWidgetItem()
                group_item.setFlags(Qt.ItemFlag.NoItemFlags)
                group_item.setSizeHint(QSize(0, 31))
                self.history_list.addItem(group_item)

                group_label = QLabel(group.upper())
                group_label.setObjectName("HistorySectionLabel")
                group_label.setAttribute(
                    Qt.WidgetAttribute.WA_TransparentForMouseEvents
                )
                self.history_list.setItemWidget(group_item, group_label)
                previous_group = group

            title = (record.get("title") or "").strip()
            domain = (record.get("domain") or "").strip()
            url = record.get("url", "")
            title = title or domain or url

            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, dict(record))
            item.setSizeHint(QSize(0, 72))
            item.setToolTip(f"{title}\n{url}")
            self.history_list.addItem(item)

            row = QFrame()
            row.setObjectName("HistoryRow")
            row.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents
            )
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 7, 13, 7)
            row_layout.setSpacing(12)

            icon = QLabel()
            icon.setFixedSize(42, 42)
            icon.setPixmap(
                bookmark_letter_icon(title, 52).pixmap(42, 42)
            )
            row_layout.addWidget(icon)

            text_layout = QVBoxLayout()
            text_layout.setContentsMargins(0, 0, 0, 0)
            text_layout.setSpacing(4)

            title_label = QLabel(title)
            title_label.setObjectName("HistoryRowTitle")
            title_label.setTextFormat(Qt.TextFormat.PlainText)

            url_label = QLabel(url)
            url_label.setObjectName("HistoryRowUrl")
            url_label.setTextFormat(Qt.TextFormat.PlainText)

            text_layout.addWidget(title_label)
            text_layout.addWidget(url_label)
            row_layout.addLayout(text_layout, 1)

            time_label = QLabel(history_time_label(record["visited_at"]))
            time_label.setObjectName("HistoryRowTime")
            row_layout.addWidget(
                time_label, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            self.history_list.setItemWidget(item, row)

        total = len(records)
        self.count_label.setText(f"{total} записей")
        self.update_actions()

    def selected_record(self):
        item = self.history_list.currentItem()
        if item is None:
            return None
        record = item.data(Qt.ItemDataRole.UserRole)
        return record if isinstance(record, dict) and record.get("id") else None

    def update_actions(self):
        selected = self.selected_record() is not None
        self.open_btn.setEnabled(selected)
        self.delete_btn.setEnabled(selected)
        self.clear_btn.setEnabled(self.history_store.count() > 0)

    def open_selected(self):
        record = self.selected_record()
        if not record:
            return
        self.openRequested.emit(record["url"])
        self.accept()

    def delete_selected(self):
        record = self.selected_record()
        if not record:
            return

        if not ask_safari_confirmation(
            self,
            "Удалить запись?",
            "Эта страница будет удалена из истории посещений.",
        ):
            return

        self.history_store.delete_visit(record["id"])
        self.refresh_list()

    def clear_history(self):
        if self.history_store.count() == 0:
            return

        if not ask_safari_confirmation(
            self,
            "Очистить историю?",
            "Все записи истории посещений будут удалены без возможности восстановления.",
        ):
            return

        self.history_store.clear()
        self.refresh_list()


# ==========================================
# DOWNLOAD MANAGER
# ==========================================

DOWNLOAD_HISTORY_FILE = DATA_DIR / "downloads.json"
DOWNLOADABLE_EXTENSIONS = {
    ".7z", ".apk", ".bin", ".bz2", ".cab", ".csv", ".doc",
    ".docx", ".dmg", ".exe", ".gz", ".iso", ".jar", ".msi",
    ".odt", ".ods", ".odp", ".ppt", ".pptx", ".rar", ".rtf",
    ".tar", ".tgz", ".xls", ".xlsx", ".zip",
}

def _safe_download_filename(value, fallback="download"):
    name = unquote(str(value or "")).replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.rstrip(". ")
    if not name or name in {".", ".."}:
        name = fallback
    if name.upper().split(".")[0] in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        name = "_" + name
    return name[:180]


def _filename_from_content_disposition(header):
    if not header:
        return ""

    match = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", header, re.IGNORECASE)
    if match:
        return _safe_download_filename(match.group(1).strip().strip('"'))

    match = re.search(r'filename\s*=\s*"?([^";]+)', header, re.IGNORECASE)
    if match:
        return _safe_download_filename(match.group(1).strip())

    return ""


def _safe_log_url(value):
    """Return URL without query/fragment so signed download tokens are not logged."""
    try:
        parsed = urlparse(str(value or ""))
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    except Exception:
        return "<URL unavailable>"


def _native_url_match_key(value):
    """Normalize a download URL for matching callbacks after redirects."""
    try:
        parsed = urlparse(str(value or ""))
        return (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            unquote(parsed.path or "").rstrip("/"),
        )
    except Exception:
        return ("", "", "")


class DownloadManager(QObject):
    """Unified download manager.

    Browser-initiated downloads are intercepted through WebView2's native
    DownloadStarting / DownloadCompleted callbacks. Direct URL downloads use
    QtNetwork and share the same UI, history and final file naming rules.
    """

    downloadAdded = Signal(dict)
    downloadUpdated = Signal(dict)
    downloadRemoved = Signal(str)

    # These signals marshal native WebView2 callbacks back to the Qt UI thread.
    nativeDownloadStarted = Signal(dict)
    nativeDownloadCompleted = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.entries = {}
        self.order = []
        self.active = {}
        self.download_directory = self._get_download_directory()
        self.download_directory.mkdir(parents=True, exist_ok=True)

        self._native_lock = threading.RLock()
        self._native_pending = {}
        self._reserved_native_paths = set()

        self.nativeDownloadStarted.connect(
            self._register_native_download,
            Qt.ConnectionType.QueuedConnection,
        )
        self.nativeDownloadCompleted.connect(
            self._finish_native_download,
            Qt.ConnectionType.QueuedConnection,
        )

        self._native_progress_timer = QTimer(self)
        self._native_progress_timer.setInterval(350)
        self._native_progress_timer.timeout.connect(self._poll_native_progress)
        self._native_progress_timer.start()

        self._load_history()

    def _get_download_directory(self):
        location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        if location:
            return Path(location)
        return Path.home() / "Downloads"

    @staticmethod
    def _path_key(path):
        if not path:
            return ""
        try:
            return str(Path(str(path)).resolve()).casefold()
        except (OSError, ValueError, TypeError):
            return str(path).casefold()

    def _load_history(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not DOWNLOAD_HISTORY_FILE.exists():
            return

        try:
            records = json.loads(
                DOWNLOAD_HISTORY_FILE.read_text(encoding="utf-8")
            )
            if not isinstance(records, list):
                return

            for record in records:
                if not isinstance(record, dict) or not record.get("id"):
                    continue

                item = dict(record)
                old_temp = item.pop("temp_path", "")
                if item.get("status") == "Загружается":
                    item["status"] = "Прервано"
                    item["error"] = "Загрузка была прервана закрытием браузера."
                    if old_temp:
                        try:
                            Path(old_temp).unlink(missing_ok=True)
                        except OSError:
                            pass

                item.setdefault("received", 0)
                item.setdefault("total", 0)
                item.setdefault("path", "")
                item.setdefault("filename", "Файл")
                item.setdefault("url", "")
                item.setdefault("created", time.time())
                item.setdefault("native", False)
                self.entries[item["id"]] = item
                self.order.append(item["id"])

            self._save_history()

        except (OSError, ValueError, json.JSONDecodeError) as error:
            print("Download history loading error:", error)

    def _save_history(self):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            payload = [
                self.entries[key]
                for key in self.order
                if key in self.entries
            ]
            temporary = DOWNLOAD_HISTORY_FILE.with_suffix(".json.tmp")
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(DOWNLOAD_HISTORY_FILE)
        except OSError as error:
            print("Download history saving error:", error)

    def _emit_updated(self, download_id):
        item = self.entries.get(download_id)
        if item:
            self.downloadUpdated.emit(dict(item))

    def _unique_path(self, filename):
        """Return a path unused by both completed files and active native downloads."""
        clean_name = _safe_download_filename(filename)
        stem = Path(clean_name).stem
        suffix = Path(clean_name).suffix

        with self._native_lock:
            counter = 0
            while True:
                name = clean_name if counter == 0 else f"{stem} ({counter}){suffix}"
                candidate = self.download_directory / name
                key = self._path_key(candidate)
                if not candidate.exists() and key not in self._reserved_native_paths:
                    return candidate
                counter += 1

    def _reserve_native_path(self, filename):
        """Reserve a collision-free destination while callbacks may be concurrent."""
        clean_name = _safe_download_filename(filename, "download.bin")
        with self._native_lock:
            candidate = self.download_directory / clean_name
            counter = 1
            while (
                candidate.exists()
                or self._path_key(candidate) in self._reserved_native_paths
            ):
                stem = Path(clean_name).stem
                suffix = Path(clean_name).suffix
                candidate = self.download_directory / f"{stem} ({counter}){suffix}"
                counter += 1
            self._reserved_native_paths.add(self._path_key(candidate))
            return candidate

    def _release_native_path(self, path):
        key = self._path_key(path)
        if key:
            with self._native_lock:
                self._reserved_native_paths.discard(key)

    # --------------------------------------
    # Native WebView2 download callbacks
    # --------------------------------------

    def native_download_started(self, url, suggested_path):
        """Choose an app-owned temp path and suppress WebView2's default UI."""
        try:
            url = str(url or "")
            suggested_text = str(suggested_path or "")
            suggested_name = suggested_text.replace("\\", "/").rsplit("/", 1)[-1]
            if not suggested_name:
                suggested_name = unquote(
                    urlparse(url).path.rsplit("/", 1)[-1]
                )
            if not suggested_name:
                suggested_name = "download.bin"

            suggested_name = _safe_download_filename(
                suggested_name,
                "download.bin",
            )

            self.download_directory.mkdir(parents=True, exist_ok=True)

            download_id = uuid.uuid4().hex
            final_path = self._reserve_native_path(suggested_name)
            temporary_path = self.download_directory / f".safari_{download_id}.part"

            record = {
                "id": download_id,
                "filename": final_path.name,
                "url": url,
                "url_match_key": _native_url_match_key(url),
                "temp_path": str(temporary_path.resolve()),
                "final_path": str(final_path.resolve()),
                "created": time.time(),
            }

            key = self._path_key(temporary_path)
            with self._native_lock:
                self._native_pending[key] = dict(record)

            self.nativeDownloadStarted.emit(dict(record))
            # Do not print signed query strings (GitHub/Azure URLs may contain tokens).
            print(f"[DOWNLOAD START] {_safe_log_url(url)}")
            print(f"[DOWNLOAD TEMP]  {temporary_path}")
            return str(temporary_path.resolve())

        except Exception as error:
            print("Native download start error:", error)
            return False

    def native_download_completed(self, url, saved_path, success):
        """Match WebView2 completion callbacks even when redirects change the URL."""
        url = str(url or "")
        saved_path_text = str(saved_path) if saved_path else ""
        key = self._path_key(saved_path_text)
        record = None

        with self._native_lock:
            if key:
                record = self._native_pending.pop(key, None)

            if record is None and url:
                exact = [
                    (pending_key, pending)
                    for pending_key, pending in self._native_pending.items()
                    if pending.get("url") == url
                ]
                if len(exact) == 1:
                    pending_key, record = exact[0]
                    self._native_pending.pop(pending_key, None)

            if record is None and url:
                target_key = _native_url_match_key(url)
                normalized = [
                    (pending_key, pending)
                    for pending_key, pending in self._native_pending.items()
                    if pending.get("url_match_key") == target_key
                    and target_key != ("", "", "")
                ]
                if len(normalized) == 1:
                    pending_key, record = normalized[0]
                    self._native_pending.pop(pending_key, None)

            # WebView2 may report a redirected final URI and a different path.
            # If only one transfer is outstanding, matching it is unambiguous.
            if record is None and len(self._native_pending) == 1:
                pending_key, record = next(iter(self._native_pending.items()))
                self._native_pending.pop(pending_key, None)

        print(
            f"[DOWNLOAD COMPLETE EVENT] success={bool(success)} "
            f"url={_safe_log_url(url)} saved_path={saved_path_text or '<empty>'}"
        )

        self.nativeDownloadCompleted.emit({
            "record": record,
            "url": url,
            "saved_path": saved_path_text,
            "success": bool(success),
        })

    def _register_native_download(self, record):
        download_id = record.get("id")
        if not download_id or download_id in self.entries:
            return

        item = {
            "id": download_id,
            "filename": record.get("filename", "Файл"),
            "url": record.get("url", ""),
            "path": "",
            "temp_path": record.get("temp_path", ""),
            "status": "Загружается",
            "received": 0,
            "total": 0,
            "created": record.get("created", time.time()),
            "error": "",
            "native": True,
        }

        self.entries[download_id] = item
        self.order.insert(0, download_id)
        self.active[download_id] = {
            "native": True,
            "temp_path": item["temp_path"],
            "record": dict(record),
            "started_monotonic": time.monotonic(),
            "last_size": 0,
            "last_change": time.monotonic(),
        }

        self._save_history()
        self.downloadAdded.emit(dict(item))

    def _finish_native_download(self, payload):
        record = payload.get("record") or {}
        download_id = record.get("id")
        url = str(payload.get("url") or "")
        saved_text = str(payload.get("saved_path") or "")

        # Recover a missing callback association from the active registry.
        if not download_id:
            target_key = _native_url_match_key(url)
            candidates = []
            for candidate_id, active in self.active.items():
                if not active.get("native"):
                    continue
                candidate_record = active.get("record", {})
                if (
                    candidate_record.get("url") == url
                    or candidate_record.get("url_match_key") == target_key
                ):
                    candidates.append((candidate_id, candidate_record))
            if not candidates:
                candidates = [
                    (candidate_id, active.get("record", {}))
                    for candidate_id, active in self.active.items()
                    if active.get("native")
                ]
            if len(candidates) == 1:
                download_id, record = candidates[0]

        if not download_id:
            print(
                "Native download completion could not be matched:",
                _safe_log_url(url),
                "saved_path=",
                saved_text or "<empty>",
            )
            return

        if download_id not in self.entries:
            self._register_native_download(record)

        item = self.entries.get(download_id)
        active = self.active.get(download_id)
        if item is None:
            self._release_native_path(record.get("final_path", ""))
            return

        success = bool(payload.get("success"))
        candidate_texts = [
            saved_text,
            record.get("temp_path", ""),
            record.get("final_path", ""),
        ]
        source_path = None
        for candidate_text in candidate_texts:
            if not candidate_text:
                continue
            candidate = Path(candidate_text)
            try:
                if candidate.is_file():
                    source_path = candidate
                    break
            except OSError:
                continue

        if success and source_path is not None:
            final_path = Path(record.get("final_path", ""))
            try:
                self.download_directory.mkdir(parents=True, exist_ok=True)

                # If WebView2 already wrote to the final path, do not rename it.
                if self._path_key(source_path) == self._path_key(final_path):
                    final_path = source_path
                else:
                    if final_path.exists():
                        self._release_native_path(final_path)
                        final_path = self._reserve_native_path(
                            item.get("filename", "download.bin")
                        )
                    os.replace(str(source_path), str(final_path))

                if not final_path.is_file():
                    raise OSError(
                        "WebView2 завершил загрузку, но итоговый файл не найден."
                    )

                item["filename"] = final_path.name
                item["path"] = str(final_path)
                item["status"] = "Завершено"
                item["error"] = ""
                item["received"] = final_path.stat().st_size
                item["total"] = item["received"]

                print(
                    f"[DOWNLOAD COMPLETE] {final_path} "
                    f"({item['received']:,} bytes)"
                )

            except OSError as error:
                item["status"] = "Ошибка"
                item["error"] = f"Не удалось сохранить файл: {error}"
                print("Native download finalize error:", error)
                try:
                    if source_path.exists():
                        source_path.unlink()
                except OSError:
                    pass
        else:
            item["status"] = "Ошибка" if success else "Прервано"
            if success:
                item["error"] = (
                    "WebView2 сообщил об успешной загрузке, "
                    "но временный и итоговый файлы не найдены."
                )
            else:
                item["error"] = (
                    "WebView2 сообщил, что загрузка завершилась ошибкой "
                    "или была прервана."
                )
            temp_text = record.get("temp_path", "")
            if temp_text:
                try:
                    Path(temp_text).unlink(missing_ok=True)
                except OSError:
                    pass
            print(
                f"[DOWNLOAD FAILED] {_safe_log_url(url)}: {item['error']}"
            )

        item.pop("temp_path", None)
        self.active.pop(download_id, None)
        self._release_native_path(record.get("final_path", ""))
        self._save_history()
        self._emit_updated(download_id)

    def _poll_native_progress(self):
        """Poll the native .part file because the wrapper currently exposes no byte-progress event."""
        now = time.monotonic()
        for download_id, active in list(self.active.items()):
            if not active.get("native"):
                continue
            item = self.entries.get(download_id)
            if not item:
                continue

            temp_path = Path(active.get("temp_path", ""))
            try:
                received = temp_path.stat().st_size if temp_path.is_file() else 0
            except OSError:
                received = 0

            if received > int(active.get("last_size", 0)):
                active["last_size"] = received
                active["last_change"] = now
                item["received"] = received
                item["total"] = 0
                item["error"] = ""
                self._emit_updated(download_id)
            elif received != int(item.get("received", 0) or 0):
                item["received"] = received
                item["total"] = 0
                self._emit_updated(download_id)

            # Don't mark it failed (WebView2 owns the transfer), but make a
            # no-data wait visible instead of leaving a silent permanent spinner.
            if (
                received == 0
                and now - float(active.get("started_monotonic", now)) > 90
                and not item.get("error")
            ):
                item["error"] = (
                    "WebView2 пока не записал данные. Проверьте соединение "
                    "или повторите загрузку."
                )
                self._emit_updated(download_id)

    # --------------------------------------
    # Manual direct-URL downloads (QtNetwork)
    # --------------------------------------

    def _insert_page_cookies(self, cookie_text, referer, target_url):
        """Copy only script-visible cookies to the exact source host's cookie jar."""
        try:
            source = QUrl(referer)
            if not source.host() or source.host().lower() != target_url.host().lower():
                return

            for part in str(cookie_text).split(";"):
                if "=" not in part:
                    continue
                name, value = part.strip().split("=", 1)
                if not name:
                    continue
                cookie = QNetworkCookie(
                    QByteArray(name.encode("utf-8")),
                    QByteArray(value.encode("utf-8")),
                )
                cookie.setDomain(source.host())
                cookie.setPath("/")
                if source.scheme().lower() == "https":
                    cookie.setSecure(True)
                self.network.cookieJar().insertCookie(cookie)
        except (AttributeError, TypeError, RuntimeError):
            pass

    def start_download(self, url, filename="", referer="", cookies="", user_agent=""):
        parsed = QUrl(str(url))
        if (
            not parsed.isValid()
            or parsed.scheme().lower() not in ("http", "https")
            or not parsed.host()
        ):
            return None

        download_id = uuid.uuid4().hex
        from_url = unquote(urlparse(parsed.toString()).path.rsplit("/", 1)[-1])
        suggested = filename or from_url or f"download_{download_id[:8]}"
        suggested = _safe_download_filename(suggested, f"download_{download_id[:8]}")

        temporary_path = self.download_directory / f".safari_{download_id}.part"
        try:
            file_handle = open(temporary_path, "wb")
        except OSError as error:
            print("Cannot create download file:", error)
            return None

        item = {
            "id": download_id,
            "filename": suggested,
            "url": parsed.toString(),
            "path": "",
            "temp_path": str(temporary_path),
            "status": "Загружается",
            "received": 0,
            "total": 0,
            "created": time.time(),
            "error": "",
            "native": False,
        }

        self.entries[download_id] = item
        self.order.insert(0, download_id)
        self.active[download_id] = {
            "file": file_handle,
            "reply": None,
            "cancelled": False,
            "suggested_name": suggested,
            "referer": referer,
            "native": False,
        }

        request = QNetworkRequest(parsed)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        request.setRawHeader(b"Accept", b"*/*")
        if user_agent:
            request.setRawHeader(b"User-Agent", user_agent.encode("utf-8", errors="ignore"))
        if referer:
            request.setRawHeader(b"Referer", referer.encode("utf-8", errors="ignore"))
        if cookies and referer:
            self._insert_page_cookies(cookies, referer, parsed)

        reply = self.network.get(request)
        self.active[download_id]["reply"] = reply
        reply.readyRead.connect(
            lambda rid=download_id, rep=reply: self._write_ready_data(rid, rep)
        )
        reply.downloadProgress.connect(
            lambda received, total, rid=download_id:
            self._on_progress(rid, received, total)
        )
        reply.finished.connect(
            lambda rid=download_id, rep=reply: self._on_finished(rid, rep)
        )

        self._save_history()
        self.downloadAdded.emit(dict(item))
        return download_id

    def _write_ready_data(self, download_id, reply):
        active = self.active.get(download_id)
        if not active or active.get("native"):
            return
        try:
            data = bytes(reply.readAll())
            if data:
                active["file"].write(data)
                active["file"].flush()
        except (OSError, RuntimeError) as error:
            item = self.entries.get(download_id)
            if item:
                item["error"] = str(error)
            active["cancelled"] = True
            reply.abort()

    def _on_progress(self, download_id, received, total):
        item = self.entries.get(download_id)
        if not item:
            return
        item["received"] = int(received)
        item["total"] = max(0, int(total))
        self._emit_updated(download_id)

    def _on_finished(self, download_id, reply):
        active = self.active.get(download_id)
        item = self.entries.get(download_id)
        if not active or not item:
            reply.deleteLater()
            return

        temporary_path = Path(item.get("temp_path", ""))
        file_handle = active.get("file")

        try:
            # Read any remaining bytes before closing the temporary file.
            self._write_ready_data(download_id, reply)

            if file_handle:
                try:
                    file_handle.flush()
                finally:
                    file_handle.close()
                    active["file"] = None

            status_code = reply.attribute(
                QNetworkRequest.Attribute.HttpStatusCodeAttribute
            )
            network_error = reply.error()
            was_cancelled = active.get("cancelled", False)

            # In Qt 6.7+ rawHeader takes str, not QByteArray/bytes.
            raw_disposition = reply.rawHeader("Content-Disposition")
            disposition = bytes(raw_disposition).decode(
                "latin-1",
                errors="replace",
            )
            server_filename = _filename_from_content_disposition(
                disposition
            )

            if was_cancelled:
                item["status"] = "Отменено"
                item["error"] = "Загрузка отменена пользователем."
                temporary_path.unlink(missing_ok=True)

            elif (
                network_error != QNetworkReply.NetworkError.NoError
                or (status_code and int(status_code) >= 400)
            ):
                item["status"] = "Ошибка"
                item["error"] = (
                    reply.errorString()
                    or f"HTTP {status_code}"
                )
                temporary_path.unlink(missing_ok=True)

            else:
                final_name = _safe_download_filename(
                    server_filename
                    or active.get("suggested_name")
                    or item.get("filename", "download"),
                    f"download_{download_id[:8]}",
                )
                final_path = self._unique_path(final_name)

                if not temporary_path.is_file():
                    raise OSError(
                        "Временный файл не найден после завершения ответа."
                    )

                try:
                    os.replace(str(temporary_path), str(final_path))
                except OSError:
                    # Windows antivirus/indexers can briefly lock the file.
                    shutil.move(str(temporary_path), str(final_path))

                if not final_path.is_file():
                    raise OSError(
                        "Файл не появился по конечному пути после сохранения."
                    )

                item["filename"] = final_path.name
                item["path"] = str(final_path)
                item["status"] = "Завершено"
                item["error"] = ""
                item["received"] = final_path.stat().st_size
                item["total"] = item["received"]

        except Exception as error:
            item["status"] = "Ошибка"
            item["error"] = f"Ошибка завершения загрузки: {error}"
            print(
                f"[MANUAL DOWNLOAD FINALIZE ERROR] "
                f"{_safe_log_url(item.get('url', ''))}: {error}"
            )
            try:
                if temporary_path.exists():
                    temporary_path.unlink()
            except OSError:
                pass

        finally:
            if file_handle:
                try:
                    if not file_handle.closed:
                        file_handle.close()
                except OSError:
                    pass

            item.pop("temp_path", None)
            self.active.pop(download_id, None)
            self._save_history()
            self._emit_updated(download_id)
            reply.deleteLater()

    def cancel_download(self, download_id):
        active = self.active.get(download_id)
        if not active:
            return False
        if active.get("native"):
            # QtWebView2 exposes start/completed callbacks but not a mid-transfer
            # DownloadOperation handle. Do not pretend a native transfer was cancelled.
            return False
        active["cancelled"] = True
        reply = active.get("reply")
        if reply:
            reply.abort()
        return True

    def remove_download(self, download_id):
        if download_id in self.active:
            if not self.cancel_download(download_id):
                return False
            return False
        if download_id not in self.entries:
            return False
        self.entries.pop(download_id, None)
        self.order = [key for key in self.order if key != download_id]
        self._save_history()
        self.downloadRemoved.emit(download_id)
        return True

    def clear_completed(self):
        removable = [
            key for key in self.order
            if key in self.entries
            and key not in self.active
            and self.entries[key].get("status") != "Загружается"
        ]
        for key in removable:
            self.entries.pop(key, None)
            self.downloadRemoved.emit(key)
        self.order = [key for key in self.order if key in self.entries]
        self._save_history()
        return len(removable)

    def open_file(self, download_id):
        item = self.entries.get(download_id)
        if not item or item.get("status") != "Завершено":
            return False
        path = Path(item.get("path", ""))
        if not path.is_file():
            return False
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_folder(self, download_id=None):
        if download_id:
            item = self.entries.get(download_id, {})
            path = Path(
                item.get("path")
                or item.get("temp_path")
                or self.download_directory
            )
            folder = path.parent
        else:
            folder = self.download_directory

        folder.mkdir(parents=True, exist_ok=True)
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def shutdown(self):
        """Stop active downloads and remove incomplete temporary files on exit."""
        if self._native_progress_timer.isActive():
            self._native_progress_timer.stop()

        for download_id, active in list(self.active.items()):
            item = self.entries.get(download_id)
            temporary_path = ""

            if item:
                item["status"] = "Прервано"
                item["error"] = "Браузер был закрыт до завершения загрузки."
                temporary_path = item.pop("temp_path", "")

            if active.get("native"):
                temporary_path = temporary_path or active.get("temp_path", "")
            else:
                reply = active.get("reply")
                if reply:
                    try:
                        reply.abort()
                    except RuntimeError:
                        pass
                file_handle = active.get("file")
                if file_handle:
                    try:
                        file_handle.close()
                    except OSError:
                        pass

            if temporary_path:
                try:
                    Path(temporary_path).unlink(missing_ok=True)
                except OSError:
                    pass

        self.active.clear()

        # A native download can receive its start callback just before the
        # queued Qt registration slot runs. Clean those orphaned .part files too.
        with self._native_lock:
            pending_records = list(self._native_pending.values())
            self._native_pending.clear()
            self._reserved_native_paths.clear()

        for record in pending_records:
            temporary_path = record.get("temp_path", "")
            if temporary_path:
                try:
                    Path(temporary_path).unlink(missing_ok=True)
                except OSError:
                    pass

        self._save_history()


class DownloadLinkDialog(MacDialog):
    """Safari-styled dialog for a direct download URL with separated fields."""

    def __init__(self, parent=None):
        super().__init__("Загрузка по ссылке", parent, allow_maximize=False)
        self.setMinimumSize(620, 420)
        self.resize(650, 440)
        self.setMaximumWidth(780)

        root = self.content_layout
        root.setContentsMargins(25, 20, 25, 24)
        root.setSpacing(13)

        heading = QLabel("Добавить загрузку")
        heading.setObjectName("DialogHeading")

        subtitle = QLabel(
            "Вставьте прямую ссылку на файл. Если имя не указать, "
            "Safari возьмёт его из ответа сервера или адреса."
        )
        subtitle.setObjectName("DialogSubtitle")
        subtitle.setWordWrap(True)

        root.addWidget(heading)
        root.addWidget(subtitle)

        # Each field lives in its own vertical group so borders can never overlap.
        url_group = QVBoxLayout()
        url_group.setContentsMargins(0, 0, 0, 0)
        url_group.setSpacing(7)

        url_label = QLabel("АДРЕС ФАЙЛА")
        url_label.setObjectName("DownloadFieldLabel")

        self.url_input = QLineEdit()
        self.url_input.setObjectName("DownloadField")
        self.url_input.setFixedHeight(44)
        self.url_input.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.url_input.setPlaceholderText("https://example.com/file.zip")

        url_group.addWidget(url_label)
        url_group.addWidget(self.url_input)
        root.addLayout(url_group)

        filename_group = QVBoxLayout()
        filename_group.setContentsMargins(0, 0, 0, 0)
        filename_group.setSpacing(7)

        filename_label = QLabel("ИМЯ ФАЙЛА · НЕОБЯЗАТЕЛЬНО")
        filename_label.setObjectName("DownloadFieldLabel")

        self.filename_input = QLineEdit()
        self.filename_input.setObjectName("DownloadField")
        self.filename_input.setFixedHeight(44)
        self.filename_input.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.filename_input.setPlaceholderText("Например, archive.zip")

        filename_group.addWidget(filename_label)
        filename_group.addWidget(self.filename_input)
        root.addLayout(filename_group)

        root.addStretch(1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        footer.setSpacing(9)
        footer.addStretch(1)

        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("SoftButton")
        cancel_btn.setMinimumHeight(38)
        cancel_btn.clicked.connect(self.reject)

        start_btn = QPushButton("Начать загрузку")
        start_btn.setObjectName("PrimaryButton")
        start_btn.setMinimumHeight(38)
        start_btn.clicked.connect(self.accept)
        start_btn.setDefault(True)

        footer.addWidget(cancel_btn)
        footer.addWidget(start_btn)
        root.addLayout(footer)

        self.setStyleSheet(DIALOG_STYLE + DOWNLOADS_STYLE + """
            QLabel#DownloadFieldLabel {
                color: #7A8496;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1px;
                padding-left: 2px;
            }
            QLineEdit#DownloadField {
                min-height: 44px;
                max-height: 44px;
                padding: 0 14px;
                border: 1px solid #DDE2EA;
                border-radius: 11px;
                background: #FFFFFF;
                color: #30394A;
                font-size: 13px;
            }
            QLineEdit#DownloadField:focus {
                border: 1px solid #91A9D6;
                background: #FFFFFF;
            }
        """)

    def accept(self):
        parsed = QUrl(self.url_input.text().strip())
        if (
            not parsed.isValid()
            or parsed.scheme().lower() not in ("http", "https")
            or not parsed.host()
        ):
            show_safari_message(
                self,
                "Некорректная ссылка",
                "Укажите прямую ссылку, начинающуюся с http:// или https://.",
                "warning",
            )
            self.url_input.setFocus()
            return

        self.download_url = parsed.toString()
        self.download_filename = self.filename_input.text().strip()
        super().accept()


class DownloadRowWidget(QFrame):
    def __init__(self, item, manager, parent=None):
        super().__init__(parent)
        self.download_id = item["id"]
        self.manager = manager
        self.setObjectName("DownloadRow")

        root = QHBoxLayout(self)
        root.setContentsMargins(13, 11, 13, 11)
        root.setSpacing(12)

        self.file_icon = QLabel()
        self.file_icon.setFixedSize(42, 42)
        self.file_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_icon.setStyleSheet(
            themed_stylesheet("background:#E8EEF9; border-radius:13px;")
        )
        self.file_icon.setPixmap(
            svg_icon("downloads", "#5577C8", 28).pixmap(28, 28)
        )
        root.addWidget(self.file_icon, 0, Qt.AlignmentFlag.AlignTop)

        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(5)

        self.name_label = QLabel()
        self.name_label.setObjectName("DownloadName")
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        self.name_label.setWordWrap(False)
        center.addWidget(self.name_label)

        self.url_label = QLabel()
        self.url_label.setObjectName("DownloadUrl")
        self.url_label.setTextFormat(Qt.TextFormat.PlainText)
        self.url_label.setWordWrap(False)
        self.url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        center.addWidget(self.url_label)

        self.progress = QProgressBar()
        self.progress.setObjectName("DownloadProgress")
        self.progress.setFixedHeight(7)
        self.progress.setTextVisible(False)
        center.addWidget(self.progress)

        self.status_label = QLabel()
        self.status_label.setObjectName("DownloadStatus")
        center.addWidget(self.status_label)
        root.addLayout(center, 1)

        actions = QVBoxLayout()
        actions.setSpacing(5)

        self.primary_action = QPushButton()
        self.primary_action.setObjectName("DownloadAction")
        self.primary_action.setFixedSize(34, 32)
        self.primary_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.primary_action.clicked.connect(self.primary_clicked)
        actions.addWidget(self.primary_action)

        self.folder_action = QPushButton()
        self.folder_action.setObjectName("DownloadAction")
        self.folder_action.setFixedSize(34, 32)
        self.folder_action.setIcon(svg_icon("globe", "#586A88", 48))
        self.folder_action.setIconSize(QSize(17, 17))
        self.folder_action.setToolTip("Открыть папку загрузок")
        self.folder_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_action.clicked.connect(
            lambda: self.manager.open_folder(self.download_id)
        )
        actions.addWidget(self.folder_action)
        root.addLayout(actions)

        self.update_item(item)

    def primary_clicked(self):
        item = self.manager.entries.get(self.download_id, {})
        if item.get("status") == "Загружается":
            self.manager.cancel_download(self.download_id)
        elif item.get("status") == "Завершено":
            if not self.manager.open_file(self.download_id):
                show_safari_message(
                    self, "Файл не найден",
                    "Не удалось открыть файл. Возможно, он был перемещён или удалён.",
                    "warning",
                )
        else:
            self.manager.remove_download(self.download_id)

    def update_item(self, item):
        self.name_label.setText(item.get("filename", "Файл"))
        self.name_label.setToolTip(item.get("filename", "Файл"))
        self.url_label.setText(item.get("url", ""))
        self.url_label.setToolTip(item.get("url", ""))

        status = item.get("status", "")
        received = int(item.get("received", 0) or 0)
        total = int(item.get("total", 0) or 0)

        if status == "Загружается":
            is_native = bool(item.get("native"))
            if total > 0:
                # Never show 100% while the file is still temporary.
                percent = max(0, min(99, int(received * 100 / total)))
                self.progress.setRange(0, 100)
                self.progress.setValue(percent)
                status_text = f"Загрузка · {format_bytes(received)} из {format_bytes(total)} · {percent}%"
            else:
                self.progress.setRange(0, 0)
                status_text = f"Загрузка · получено {format_bytes(received)}"
                if is_native:
                    status_text += " · WebView2"
                if item.get("error"):
                    status_text += " · " + str(item["error"])
            if is_native:
                self.primary_action.setIcon(svg_icon("downloads", "#A2AABA", 48))
                self.primary_action.setToolTip(
                    "Эта загрузка управляется WebView2; отмена через текущий API недоступна"
                )
                self.primary_action.setEnabled(False)
            else:
                self.primary_action.setIcon(svg_icon("close", "#B94F5A", 48))
                self.primary_action.setToolTip("Отменить загрузку")
                self.primary_action.setEnabled(True)
            self.primary_action.setIconSize(QSize(17, 17))
            self.folder_action.setVisible(False)
        else:
            self.primary_action.setEnabled(True)
            self.progress.setRange(0, 100)
            self.progress.setValue(100 if status == "Завершено" else 0)
            status_text = status
            if item.get("error"):
                status_text += " · " + str(item["error"])
            if status == "Завершено":
                status_text += f" · {format_bytes(received)}"
                self.primary_action.setIcon(svg_icon("globe", "#426DAF", 48))
                self.primary_action.setToolTip("Открыть файл")
                self.folder_action.setVisible(True)
            else:
                self.primary_action.setIcon(svg_icon("delete", "#A2AABA", 48))
                self.primary_action.setToolTip("Убрать из списка")
                self.folder_action.setVisible(bool(item.get("path")))
            self.primary_action.setIconSize(QSize(17, 17))

        self.status_label.setText(status_text)


class DownloadsDialog(MacDialog):
    """Safari-style download manager with progress, cancel, open and folder actions."""

    def __init__(self, manager, parent=None):
        super().__init__("Загрузки", parent, allow_maximize=True)
        self.manager = manager
        self.resize(850, 660)
        self.setMinimumSize(680, 500)
        self.setMaximumSize(1200, 950)
        self.rows = {}

        root = self.content_layout
        root.setContentsMargins(23, 19, 23, 20)
        root.setSpacing(13)

        hero = QFrame()
        hero.setObjectName("DownloadsHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(15, 12, 15, 12)
        hero_layout.setSpacing(13)

        icon_label = QLabel()
        icon_label.setObjectName("DownloadsHeroIcon")
        icon_label.setFixedSize(48, 48)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(
            svg_icon("downloads", "#FFFFFF", 31).pixmap(31, 31)
        )
        hero_layout.addWidget(icon_label)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(3)
        heading = QLabel("Ваши загрузки")
        heading.setObjectName("DownloadsHeading")
        subtitle = QLabel("Следите за файлами, отменяйте загрузки и открывайте готовые документы.")
        subtitle.setObjectName("DownloadsSubtitle")
        subtitle.setWordWrap(True)
        text_layout.addWidget(heading)
        text_layout.addWidget(subtitle)
        hero_layout.addLayout(text_layout, 1)

        self.count_label = QLabel()
        self.count_label.setObjectName("DownloadsCount")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_layout.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(hero)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.add_url_btn = QPushButton("Загрузить по ссылке")
        self.add_url_btn.setObjectName("SoftPrimaryButton")
        self.add_url_btn.setIcon(svg_icon("add", "#4C6EAF", 48))
        self.add_url_btn.setIconSize(QSize(16, 16))
        self.add_url_btn.clicked.connect(self.add_by_url)

        self.open_folder_btn = QPushButton("Открыть папку")
        self.open_folder_btn.setObjectName("SoftButton")
        self.open_folder_btn.setIcon(svg_icon("downloads", "#59677F", 48))
        self.open_folder_btn.setIconSize(QSize(16, 16))
        self.open_folder_btn.clicked.connect(lambda: manager.open_folder())

        self.clear_btn = QPushButton("Очистить список")
        self.clear_btn.setObjectName("DangerButton")
        self.clear_btn.clicked.connect(self.clear_list)
        actions.addWidget(self.add_url_btn)
        actions.addWidget(self.open_folder_btn)
        actions.addStretch(1)
        actions.addWidget(self.clear_btn)
        root.addLayout(actions)

        self.download_list = QListWidget()
        self.download_list.setObjectName("DownloadsList")
        self.download_list.setFrameShape(QFrame.Shape.NoFrame)
        self.download_list.setSpacing(7)
        root.addWidget(self.download_list, 1)

        self.empty_label = QLabel("Здесь пока нет загрузок.\nНажмите «Загрузить по ссылке» или скачайте файл с сайта.")
        self.empty_label.setObjectName("DownloadsEmpty")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty_label)

        footer = QHBoxLayout()
        location = QLabel(str(manager.download_directory))
        location.setObjectName("DownloadsLocation")
        location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        footer.addWidget(location, 1)
        done_btn = QPushButton("Готово")
        done_btn.setObjectName("PrimaryButton")
        done_btn.clicked.connect(self.accept)
        done_btn.setDefault(True)
        footer.addWidget(done_btn)
        root.addLayout(footer)

        self.setStyleSheet(DIALOG_STYLE + DOWNLOADS_STYLE)

        self.manager.downloadAdded.connect(self.add_row)
        self.manager.downloadUpdated.connect(self.update_row)
        self.manager.downloadRemoved.connect(self.remove_row)

        for download_id in reversed(self.manager.order):
            item = self.manager.entries.get(download_id)
            if item:
                self.add_row(item)
        self.update_summary()

    def add_row(self, item):
        download_id = item["id"]
        if download_id in self.rows:
            self.update_row(item)
            return

        list_item = QListWidgetItem()
        list_item.setSizeHint(QSize(0, 108))
        self.download_list.insertItem(0, list_item)
        widget = DownloadRowWidget(item, self.manager, self.download_list)
        self.download_list.setItemWidget(list_item, widget)
        self.rows[download_id] = (list_item, widget)
        self.update_summary()

    def update_row(self, item):
        download_id = item.get("id")
        pair = self.rows.get(download_id)
        if pair:
            pair[1].update_item(item)
        else:
            self.add_row(item)
        self.update_summary()

    def remove_row(self, download_id):
        pair = self.rows.pop(download_id, None)
        if pair:
            item, widget = pair
            row = self.download_list.row(item)
            self.download_list.takeItem(row)
            widget.deleteLater()
        self.update_summary()

    def update_summary(self):
        total = len(self.manager.entries)
        active = len(self.manager.active)
        self.count_label.setText(f"{total} · активных {active}")
        self.empty_label.setVisible(total == 0)
        self.download_list.setVisible(total > 0)
        self.clear_btn.setEnabled(any(
            key not in self.manager.active
            for key in self.manager.entries
        ))

    def add_by_url(self):
        dialog = DownloadLinkDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        download_id = self.manager.start_download(
            dialog.download_url,
            filename=dialog.download_filename,
        )
        if not download_id:
            show_safari_message(
                self, "Не удалось начать загрузку",
                "Проверьте ссылку и подключение к интернету.",
                "error",
            )

    def clear_list(self):
        finished = [
            key for key in self.manager.order
            if key not in self.manager.active
        ]
        if not finished:
            return
        if not ask_safari_confirmation(
            self,
            "Очистить список загрузок?",
            "Записи о завершённых, отменённых и прерванных загрузках будут удалены. Сами скачанные файлы останутся на диске.",
        ):
            return
        self.manager.clear_completed()


def format_bytes(value):
    number = float(max(0, int(value or 0)))
    units = ("Б", "КБ", "МБ", "ГБ", "ТБ")
    for unit in units:
        if number < 1024 or unit == units[-1]:
            return f"{number:.1f} {unit}" if unit != "Б" else f"{int(number)} Б"
        number /= 1024
    return f"{number:.1f} ТБ"


DOWNLOADS_STYLE = """
QFrame#DownloadsHero {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #EEF3FC, stop:1 #E7EDF8);
    border: 1px solid #E0E7F2;
    border-radius: 14px;
}
QLabel#DownloadsHeroIcon {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #6689D1, stop:1 #405F9F);
    border-radius: 15px;
}
QLabel#DownloadsHeading { color: #273247; font-size: 18px; font-weight: 700; }
QLabel#DownloadsSubtitle { color: #7A8496; font-size: 11px; }
QLabel#DownloadsCount {
    background: #DDE7F8; color: #4C6799; border: 1px solid #D2DFF2;
    border-radius: 11px; padding: 6px 11px; font-size: 11px;
    font-weight: 700; min-width: 100px;
}
QListWidget#DownloadsList {
    background: #EEF1F6; border: 1px solid #E0E5ED;
    border-radius: 14px; padding: 7px; outline: none;
}
QListWidget#DownloadsList::item {
    background: transparent; border: none; margin: 1px;
}
QFrame#DownloadRow {
    background: #FFFFFF; border: 1px solid #E5E9F0; border-radius: 12px;
}
QFrame#DownloadRow:hover { border-color: #D1DBEE; background: #FCFDFF; }
QLabel#DownloadName { color: #2D3545; font-size: 12px; font-weight: 700; }
QLabel#DownloadUrl { color: #8993A3; font-size: 9px; }
QLabel#DownloadStatus { color: #758198; font-size: 10px; }
QProgressBar#DownloadProgress {
    background: #E8EDF5; border: none; border-radius: 3px;
}
QProgressBar#DownloadProgress::chunk {
    background: #6689D1; border-radius: 3px;
}
QPushButton#DownloadAction {
    min-width: 32px; max-width: 32px; min-height: 30px; max-height: 30px;
    padding: 0; border: 1px solid #E1E6EF; border-radius: 9px;
    background: #F8FAFD;
}
QPushButton#DownloadAction:hover { background: #EAF0FC; border-color: #CAD7EC; }
QLabel#DownloadsEmpty { color: #8993A4; font-size: 12px; padding: 25px; }
QLabel#DownloadsLocation { color: #8993A4; font-size: 10px; }
"""


# ==========================================
# START PAGE HTML
# ==========================================

DARK_START_PAGE_CSS = r"""
body[data-theme="dark"] {
    color: #F2F4F8 !important;
    background-color: #111722 !important;
}
body[data-theme="dark"][data-background="aurora"] {
    background-image:
        radial-gradient(ellipse at 14% 10%, rgba(61,91,151,.36), transparent 42%),
        radial-gradient(ellipse at 88% 18%, rgba(103,66,145,.28), transparent 38%),
        linear-gradient(135deg, #111722 0%, #171A2A 52%, #111D2A 100%) !important;
}
body[data-theme="dark"][data-background="ocean"] {
    background-image:
        radial-gradient(ellipse at 18% 10%, rgba(34,113,145,.32), transparent 44%),
        linear-gradient(135deg, #101A25 0%, #142433 55%, #111B2B 100%) !important;
}
body[data-theme="dark"][data-background="sunset"] {
    background-image:
        radial-gradient(ellipse at 78% 8%, rgba(153,77,92,.28), transparent 42%),
        linear-gradient(135deg, #211923 0%, #25202D 52%, #171D2B 100%) !important;
}
body[data-theme="dark"][data-background="graphite"] {
    background-image: linear-gradient(135deg, #17191F 0%, #20232B 52%, #171A20 100%) !important;
}
body[data-theme="dark"][data-background="minimal"] {
    background-image: linear-gradient(135deg, #181A20 0%, #20232A 100%) !important;
}
body[data-theme="dark"][data-background="custom"] {
    background-image:
        linear-gradient(rgba(7,11,18,.58), rgba(7,11,18,.58)),
        url("__SAFARI_CUSTOM_BACKGROUND_DATA__") !important;
    background-size: cover !important;
    background-position: center center !important;
    background-repeat: no-repeat !important;
    background-attachment: fixed !important;
}
body[data-theme="dark"] .brand,
body[data-theme="dark"] h1 { color: #F4F6FA !important; }
body[data-theme="dark"] .brand-symbol {
    background: rgba(255,255,255,.09) !important;
    border-color: rgba(255,255,255,.13) !important;
}
body[data-theme="dark"] .time { color: #F0F2F7 !important; }
body[data-theme="dark"] .date,
body[data-theme="dark"] .subtitle,
body[data-theme="dark"] .section-description { color: #A7AFBE !important; }
body[data-theme="dark"] .eyebrow { color: #A6B6D2 !important; }
body[data-theme="dark"] .search-box {
    background: rgba(27,32,43,.88) !important;
    border-color: rgba(255,255,255,.14) !important;
    box-shadow: 0 18px 50px rgba(0,0,0,.22) !important;
}
body[data-theme="dark"] .search-box:focus-within {
    border-color: rgba(85,151,255,.85) !important;
    box-shadow: 0 0 0 4px rgba(54,126,235,.16), 0 18px 50px rgba(0,0,0,.22) !important;
}
body[data-theme="dark"] .search-icon { color: #A9B2C2 !important; }
body[data-theme="dark"] .search-input { color: #F4F6FA !important; }
body[data-theme="dark"] .search-input::placeholder { color: #8C96A8 !important; }
body[data-theme="dark"] .section-title { color: #E8ECF4 !important; }
body[data-theme="dark"] .favorite {
    color: #EDF1F8 !important;
    background: rgba(28,34,46,.82) !important;
    border-color: rgba(255,255,255,.11) !important;
    box-shadow: 0 10px 28px rgba(0,0,0,.16) !important;
}
body[data-theme="dark"] .favorite:hover {
    background: rgba(39,48,64,.94) !important;
    border-color: rgba(132,168,226,.35) !important;
    box-shadow: 0 16px 34px rgba(0,0,0,.24) !important;
}
body[data-theme="dark"] .fav-icon { background: rgba(255,255,255,.09) !important; }
body[data-theme="dark"] .fav-fallback { color: #E7ECF6 !important; }
body[data-theme="dark"] .fav-url { color: #9CA7B8 !important; }
body[data-theme="dark"] .empty-favorites {
    color: #A9B2C0 !important;
    background: rgba(28,34,46,.72) !important;
    border-color: rgba(255,255,255,.17) !important;
}
body[data-theme="dark"] .recent-site {
    color: #EDF1F8 !important;
    background: rgba(28,34,46,.78) !important;
    border-color: rgba(255,255,255,.11) !important;
}
body[data-theme="dark"] .recent-site:hover {
    background: rgba(39,48,64,.94) !important;
}
body[data-theme="dark"] .recent-icon { background: rgba(255,255,255,.09) !important; }
body[data-theme="dark"] .recent-fallback { color: #E7ECF6 !important; }
body[data-theme="dark"] .recent-domain,
body[data-theme="dark"] .recent-time { color: #9CA7B8 !important; }
body[data-theme="dark"] .empty-recent {
    color: #A9B2C0 !important;
    background: rgba(28,34,46,.62) !important;
    border-color: rgba(255,255,255,.15) !important;
}
body[data-theme="dark"] .footer { color: #778295 !important; }
body[data-theme="dark"] ::-webkit-scrollbar-track { background: #111722; }
body[data-theme="dark"] ::-webkit-scrollbar-thumb {
    background: #414A5A;
    border-radius: 6px;
    border: 2px solid #111722;
}
"""


START_PAGE_HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Начальная страница — SafariWindows</title>
<style>
* { box-sizing: border-box; }
html, body { margin: 0; min-height: 100%; }
body {
    min-height: 100vh;
    overflow-x: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    color: #202633;
    background: #EFF3FA;
    transition: background .25s ease, color .25s ease;
}
body[data-background="aurora"] {
    background:
        radial-gradient(ellipse at 12% 8%, rgba(142,178,239,.42), transparent 42%),
        radial-gradient(ellipse at 88% 12%, rgba(194,166,235,.34), transparent 39%),
        linear-gradient(135deg, #EDF3FC 0%, #F5F2FB 52%, #EEF5FC 100%);
}
body[data-background="ocean"] {
    background:
        radial-gradient(ellipse at 14% 8%, rgba(116,203,222,.35), transparent 42%),
        radial-gradient(ellipse at 90% 16%, rgba(126,166,224,.32), transparent 40%),
        linear-gradient(135deg, #EAF7FA 0%, #EDF3FC 54%, #E7F0FA 100%);
}
body[data-background="sunset"] {
    background:
        radial-gradient(ellipse at 84% 8%, rgba(247,174,150,.38), transparent 43%),
        radial-gradient(ellipse at 12% 90%, rgba(212,170,221,.30), transparent 42%),
        linear-gradient(135deg, #FFF1E9 0%, #F8EFF4 52%, #EEF1FA 100%);
}
body[data-background="graphite"] {
    background: linear-gradient(135deg, #E8EBF0 0%, #F4F5F7 52%, #E7EAF0 100%);
}
body[data-background="minimal"] { background: #F4F5F7; }
body[data-background="custom"] {
    background-image:
        linear-gradient(rgba(245,248,253,.36), rgba(245,248,253,.36)),
        url("__SAFARI_CUSTOM_BACKGROUND_DATA__");
    background-size: cover;
    background-position: center center;
    background-repeat: no-repeat;
    background-attachment: fixed;
}

.page-shell {
    position: relative;
    z-index: 1;
    width: min(100% - 64px, 1080px);
    margin: 0 auto;
    padding: 34px 0 42px;
}
.topbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 74px;
}
.brand {
    display: flex;
    align-items: center;
    gap: 11px;
    color: #202633;
    font-size: 16px;
    font-weight: 720;
    letter-spacing: -.25px;
}
.brand-symbol {
    width: 39px;
    height: 39px;
    display: grid;
    place-items: center;
    border-radius: 14px;
    background: rgba(255,255,255,.72);
    border: 1px solid rgba(255,255,255,.82);
    box-shadow: 0 5px 18px rgba(40,58,90,.08);
    backdrop-filter: blur(12px);
}
.brand-meta {
    display: flex;
    flex-direction: column;
    gap: 2px;
}
.brand-caption {
    color: #8994A7;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1.55px;
}
.datetime { text-align: right; }
.time {
    color: #283449;
    font-size: 22px;
    font-weight: 650;
    letter-spacing: -.5px;
    font-variant-numeric: tabular-nums;
}
.date {
    margin-top: 4px;
    color: #8792A4;
    font-size: 11px;
    text-transform: capitalize;
}
.hero {
    text-align: center;
    margin: 0 auto 74px;
}
.eyebrow {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 17px;
    color: #7285A5;
    font-size: 9px;
    font-weight: 750;
    letter-spacing: 2.5px;
}
.eyebrow::before, .eyebrow::after {
    content: "";
    width: 20px;
    height: 1px;
    background: currentColor;
    opacity: .45;
}
h1 {
    margin: 0;
    color: #202B3D;
    font-size: clamp(38px, 5vw, 56px);
    font-weight: 680;
    letter-spacing: -2.4px;
    line-height: 1.08;
}
.subtitle {
    margin: 13px 0 30px;
    color: #77849A;
    font-size: 14px;
}
.search-form { width: min(100%, 690px); margin: 0 auto; }
.search-box {
    display: flex;
    align-items: center;
    gap: 13px;
    height: 60px;
    padding: 0 10px 0 21px;
    background: rgba(255,255,255,.78);
    border: 1px solid rgba(255,255,255,.95);
    border-radius: 17px;
    box-shadow: 0 16px 42px rgba(48,67,105,.09), 0 2px 7px rgba(48,67,105,.04);
    backdrop-filter: blur(18px);
    transition: border-color .18s, box-shadow .18s, transform .18s;
}
.search-box:focus-within {
    border-color: rgba(63,131,232,.48);
    box-shadow: 0 0 0 4px rgba(63,131,232,.10), 0 18px 45px rgba(48,67,105,.12);
    transform: translateY(-1px);
}
.search-icon { color: #8190A7; font-size: 21px; line-height: 1; }
.search-input {
    flex: 1;
    min-width: 0;
    height: 100%;
    border: 0;
    outline: none;
    color: #263247;
    background: transparent;
    font-size: 14px;
}
.search-input::placeholder { color: #9AA5B5; }
.search-button {
    width: 40px;
    height: 40px;
    border: 0;
    border-radius: 12px;
    background: linear-gradient(135deg, #568FE2, #3972CB);
    color: white;
    cursor: pointer;
    font-size: 20px;
    box-shadow: 0 5px 13px rgba(57,114,203,.22);
    transition: transform .18s, filter .18s;
}
.search-button:hover { transform: translateY(-1px); filter: brightness(1.06); }
.search-note {
    margin-top: 12px;
    color: #9AA4B3;
    font-size: 10px;
}
.section-heading {
    display: flex;
    justify-content: space-between;
    align-items: end;
    margin-bottom: 17px;
}
.section-title {
    color: #354156;
    font-size: 14px;
    font-weight: 730;
    letter-spacing: -.15px;
}
.section-description { color: #98A2B1; font-size: 10px; }
.favorites {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 13px;
}
.favorite {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 15px;
    min-width: 0;
    min-height: 122px;
    padding: 17px 17px 15px;
    text-decoration: none;
    color: #273348;
    background: rgba(255,255,255,.68);
    border: 1px solid rgba(255,255,255,.88);
    border-radius: 16px;
    box-shadow: 0 7px 22px rgba(49,66,98,.045);
    backdrop-filter: blur(14px);
    transition: transform .18s, background .18s, border-color .18s, box-shadow .18s;
}
.favorite:hover {
    transform: translateY(-3px);
    background: rgba(255,255,255,.91);
    border-color: rgba(255,255,255,1);
    box-shadow: 0 15px 30px rgba(49,66,98,.10);
}
.fav-icon {
    flex-shrink: 0;
    display: grid;
    place-items: center;
    width: 43px;
    height: 43px;
    border-radius: 13px;
    background: rgba(235,240,248,.92);
}
.fav-icon img {
    width: 27px;
    height: 27px;
    object-fit: contain;
    border-radius: 5px;
    image-rendering: auto;
}
.fav-fallback {
    display: none;
    color: #52627C;
    font-size: 18px;
    font-weight: 750;
}
.fav-info { width: 100%; min-width: 0; }
.fav-name {
    overflow: hidden;
    color: inherit;
    font-size: 12px;
    font-weight: 700;
    white-space: nowrap;
    text-overflow: ellipsis;
}
.fav-url {
    overflow: hidden;
    margin-top: 5px;
    color: #98A2B1;
    font-size: 10px;
    white-space: nowrap;
    text-overflow: ellipsis;
}
.empty-favorites {
    grid-column: 1 / -1;
    text-align: center;
    color: #8793A5;
    padding: 34px;
    background: rgba(255,255,255,.56);
    border: 1px dashed rgba(132,148,174,.38);
    border-radius: 16px;
    line-height: 1.8;
}
.recent-section { margin-top: 38px; }
.recent-sites { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.recent-site {
    display: flex; align-items: center; gap: 12px; min-width: 0; padding: 11px 13px;
    text-decoration: none; color: #2B374B; background: rgba(255,255,255,.58);
    border: 1px solid rgba(255,255,255,.78); border-radius: 13px; backdrop-filter: blur(12px);
    transition: transform .18s, background .18s, box-shadow .18s;
}
.recent-site:hover { transform: translateY(-2px); background: rgba(255,255,255,.88); box-shadow: 0 9px 22px rgba(49,66,98,.08); }
.recent-icon { flex-shrink: 0; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 11px; background: rgba(235,240,248,.92); }
.recent-icon img { width: 23px; height: 23px; object-fit: contain; border-radius: 4px; }
.recent-fallback { display: none; color: #52627C; font-size: 15px; font-weight: 750; }
.recent-info { flex: 1; min-width: 0; }
.recent-name { overflow: hidden; color: inherit; font-size: 11px; font-weight: 700; white-space: nowrap; text-overflow: ellipsis; }
.recent-domain { overflow: hidden; margin-top: 4px; color: #98A2B1; font-size: 9px; white-space: nowrap; text-overflow: ellipsis; }
.recent-time { flex-shrink: 0; color: #9AA5B4; font-size: 9px; }
.empty-recent { grid-column: 1 / -1; padding: 23px; color: #8D98A8; text-align: center; background: rgba(255,255,255,.42); border: 1px dashed rgba(132,148,174,.30); border-radius: 13px; font-size: 11px; }
.footer {
    margin-top: 64px;
    text-align: center;
    color: #A3ADBB;
    font-size: 9px;
    font-weight: 650;
    letter-spacing: 1.35px;
}
@media (max-width: 820px) {
    .page-shell { width: min(100% - 42px, 700px); }
    .topbar { margin-bottom: 62px; }
    .favorites { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
    .page-shell { width: calc(100% - 30px); padding-top: 24px; }
    .topbar { margin-bottom: 55px; }
    .brand-caption { display: none; }
    .hero { margin-bottom: 55px; }
    h1 { letter-spacing: -1.5px; }
    .favorites { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .favorite { min-height: 112px; padding: 14px; }
    .recent-sites { grid-template-columns: minmax(0, 1fr); }
    .section-description { display: none; }
}
</style>
</head>
<body data-background="__SAFARI_START_BACKGROUND__" data-theme="__SAFARI_THEME__">
<main class="page-shell">
<header class="topbar">
    <div class="brand">
        <div class="brand-symbol">
            <svg viewBox="0 0 64 64" width="29" height="29" aria-hidden="true">
                <defs>
                    <linearGradient id="compassFace" x1="0" y1="0" x2="0.8" y2="1">
                        <stop offset="0" stop-color="#FFFFFF"/>
                        <stop offset="1" stop-color="#DCE7F7"/>
                    </linearGradient>
                    <linearGradient id="needleRed" x1="0" y1="0" x2="1" y2="1">
                        <stop offset="0" stop-color="#FF8187"/>
                        <stop offset="1" stop-color="#D94357"/>
                    </linearGradient>
                    <linearGradient id="needleBlue" x1="0" y1="0" x2="1" y2="1">
                        <stop offset="0" stop-color="#83C3FF"/>
                        <stop offset="1" stop-color="#386CBF"/>
                    </linearGradient>
                </defs>
                <circle cx="32" cy="32" r="30" fill="#FFFFFF"/>
                <circle cx="32" cy="32" r="27.5" fill="url(#compassFace)" stroke="#B8C9E2" stroke-width="1.2"/>
                <circle cx="32" cy="32" r="22.5" fill="none" stroke="#B9C9DF" stroke-width="1"/>
                <path d="M45 15 35.3 35.3 15 45 24.7 24.7Z" fill="#8AA2C5" opacity=".18"/>
                <path d="M45 15 35.3 35.3 24.7 24.7Z" fill="url(#needleRed)"/>
                <path d="M45 15 35.3 35.3 15 45Z" fill="url(#needleBlue)"/>
                <circle cx="32" cy="32" r="3.5" fill="#FFFFFF" stroke="#8EA3C3" stroke-width="1"/>
                <circle cx="32" cy="32" r="1.2" fill="#5575AE"/>
            </svg>
        </div>
        <div class="brand-meta">
            <span>SafariWindows</span>
            <span class="brand-caption">YOUR BROWSER</span>
        </div>
    </div>
    <div class="datetime">
        <div class="time" id="clock">00:00</div>
        <div class="date" id="date"></div>
    </div>
</header>

<section class="hero">
    <div class="eyebrow">YOUR PERSONAL SPACE</div>
    <h1 id="greeting">Добро пожаловать</h1>
    <div class="subtitle">Что хотите найти сегодня?</div>
    <form class="search-form" id="searchForm">
        <div class="search-box">
            <span class="search-icon">⌕</span>
            <input class="search-input" id="searchInput" type="text"
                   placeholder="Поиск или адрес сайта..." autocomplete="off" autofocus>
            <button class="search-button" type="submit" aria-label="Искать">→</button>
        </div>
    </form>
    <div class="search-note">Введите запрос или адрес сайта и нажмите Enter</div>
</section>

<section class="favorites-section">
    <div class="section-heading">
        <div class="section-title">Быстрый доступ</div>
        <div class="section-description">Ваши избранные сайты</div>
    </div>
    <div class="favorites"><!--BOOKMARKS--></div>
</section>

<section class="recent-section">
    <div class="section-heading">
        <div class="section-title">Недавно посещённые</div>
        <div class="section-description">Продолжить просмотр</div>
    </div>
    <div class="recent-sites"><!--RECENT_SITES--></div>
</section>

<footer class="footer">SAFARIWINDOWS · POWERED BY WEBVIEW2</footer>
</main>

<script>
function updateClock() {
    const now = new Date();
    document.getElementById("clock").textContent =
        now.toLocaleTimeString("ru-RU", {hour:"2-digit", minute:"2-digit"});
    document.getElementById("date").textContent =
        now.toLocaleDateString("ru-RU", {weekday:"long", day:"numeric", month:"long"});
    const hour = now.getHours();
    let greeting = "Добрый день";
    if (hour >= 5 && hour < 12) greeting = "Доброе утро";
    else if (hour >= 12 && hour < 18) greeting = "Добрый день";
    else if (hour >= 18 && hour < 23) greeting = "Добрый вечер";
    else greeting = "Доброй ночи";
    document.getElementById("greeting").textContent = greeting;
}
updateClock();
setInterval(updateClock, 1000);

document.getElementById("searchForm").addEventListener("submit", function(event) {
    event.preventDefault();
    const value = document.getElementById("searchInput").value.trim();
    if (!value) return;
    const hasProtocol = /^https?:\/\//i.test(value);
    const isLocalhost = /^(localhost|127\.0\.0\.1)(:\d+)?(\/.*)?$/i.test(value);
    const isDomain = /^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d+)?(\/.*)?$/i.test(value);
    if (hasProtocol) window.location.href = value;
    else if (isLocalhost) window.location.href = "http://" + value;
    else if (isDomain && !value.includes(" ")) window.location.href = "https://" + value;
    else window.location.href = __SAFARI_SEARCH_URL_TEMPLATE__.replace("{query}", encodeURIComponent(value));
});
</script>
</body>
</html>
"""


# ==========================================
# WINDOWS API CONSTANTS
# ==========================================

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCLBUTTONDBLCLK = 0x00A3
GWL_STYLE = -16
WS_POPUP = 0x80000000
WS_OVERLAPPEDWINDOW = 0x00CF0000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
HTCLIENT = 1
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17


# ==========================================
# BROWSER SETTINGS WINDOW
# ==========================================

SETTINGS_STYLE = """
QFrame#SettingsSidebar {
    background: #ECECF0;
    border: 1px solid #DEDEE3;
    border-radius: 10px;
}
QListWidget#SettingsNavigation {
    background: transparent;
    border: none;
    outline: none;
    padding: 7px;
    color: #4A4A50;
    font-size: 12px;
}
QListWidget#SettingsNavigation::item {
    min-height: 34px;
    padding: 0 10px;
    border-radius: 7px;
}
QListWidget#SettingsNavigation::item:hover { background: #E1E1E6; }
QListWidget#SettingsNavigation::item:selected {
    background: #FFFFFF;
    color: #1D1D1F;
    border: 1px solid #D8D8DE;
}
QFrame#SettingsCard {
    background: #FFFFFF;
    border: 1px solid #E1E1E6;
    border-radius: 10px;
}
QLabel#SettingsPageTitle {
    color: #1D1D1F;
    font-size: 20px;
    font-weight: 700;
}
QLabel#SettingsPageSubtitle {
    color: #77777D;
    font-size: 11px;
}
QLabel#SettingsFieldTitle {
    color: #303034;
    font-size: 12px;
    font-weight: 600;
}
QLabel#SettingsHint {
    color: #88888E;
    font-size: 10px;
}
QComboBox#SettingsCombo {
    min-height: 28px;
    min-width: 180px;
    padding: 2px 9px;
    border: 1px solid #D1D1D6;
    border-radius: 7px;
    background: #FFFFFF;
    color: #1D1D1F;
}
QComboBox#SettingsCombo:hover { border-color: #AFAFB7; }
QComboBox#SettingsCombo::drop-down { border: none; width: 25px; }
QCheckBox#SettingsCheck {
    color: #303034;
    font-size: 12px;
    spacing: 9px;
}
QCheckBox#SettingsCheck::indicator {
    width: 16px;
    height: 16px;
}
QLineEdit#SettingsPath {
    min-height: 25px;
    padding: 5px 9px;
    border: 1px solid #D1D1D6;
    border-radius: 7px;
    background: #FFFFFF;
}
QPushButton#SettingsBrowse {
    min-height: 27px;
    padding: 5px 12px;
}
"""


class BrowserSettingsDialog(MacDialog):
    """Classic Safari-style settings dialog with a small category sidebar."""

    def __init__(self, settings, download_directory, parent=None):
        super().__init__("Настройки", parent, allow_maximize=False)
        self.setMinimumSize(760, 530)
        self.resize(790, 550)
        self._settings = dict(DEFAULT_SETTINGS)
        self._settings.update(settings or {})
        self._download_directory = str(download_directory or "")
        password_manager = getattr(parent, "password_manager", None)
        self._password_count = int(password_manager.count() if password_manager else 0)
        self._password_manager_callback = getattr(parent, "show_password_manager", None)
        self._password_bridge_supported = bool(
            getattr(password_manager, "bridge_supported", False)
        )
        self._update_manager = getattr(parent, "update_manager", None)

        self.content_layout.setContentsMargins(17, 15, 17, 15)
        self.content_layout.setSpacing(12)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)

        self.navigation = QListWidget()
        self.navigation.setObjectName("SettingsNavigation")
        self.navigation.setFixedWidth(158)
        self.navigation.setSpacing(3)
        for label in ("Основные", "Внешний вид", "Поиск", "Загрузки", "Приватность", "Пароли", "Обновления"):  
            self.navigation.addItem(label)
        body.addWidget(self.navigation)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_general_page())
        self.pages.addWidget(self._build_appearance_page())
        self.pages.addWidget(self._build_search_page())
        self.pages.addWidget(self._build_downloads_page())
        self.pages.addWidget(self._build_privacy_page())
        self.pages.addWidget(self._build_passwords_page())
        self.pages.addWidget(self._build_updates_page())
        body.addWidget(self.pages, 1)
        self.content_layout.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_button = QPushButton("Отмена")
        cancel_button.setObjectName("SoftButton")
        cancel_button.clicked.connect(self.reject)
        save_button = QPushButton("Сохранить")
        save_button.setObjectName("PrimaryButton")
        save_button.clicked.connect(self.accept)
        footer.addWidget(cancel_button)
        footer.addWidget(save_button)
        self.content_layout.addLayout(footer)

        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.navigation.setCurrentRow(0)
        self.setStyleSheet(DIALOG_STYLE + SETTINGS_STYLE)

    def _make_page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 2, 4, 4)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("SettingsPageTitle")
        layout.addWidget(heading)
        description = QLabel(subtitle)
        description.setObjectName("SettingsPageSubtitle")
        description.setWordWrap(True)
        layout.addWidget(description)
        return page, layout

    @staticmethod
    def _make_card(parent_layout):
        card = QFrame()
        card.setObjectName("SettingsCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(9)
        parent_layout.addWidget(card)
        return card, card_layout

    def _build_general_page(self):
        page, layout = self._make_page(
            "Основные",
            "Настройте поведение главной кнопки браузера.",
        )
        card, card_layout = self._make_card(layout)
        title = QLabel("Домашняя страница")
        title.setObjectName("SettingsFieldTitle")
        card_layout.addWidget(title)
        self.home_page_edit = QLineEdit(str(self._settings.get("home_page", "") or ""))
        self.home_page_edit.setObjectName("SettingsPath")
        self.home_page_edit.setPlaceholderText("Оставьте пустым, чтобы открывать стартовую страницу Safari")
        card_layout.addWidget(self.home_page_edit)
        hint = QLabel(
            "Пустое поле — встроенная стартовая страница Safari. "
            "Можно указать адрес сайта, например https://example.com."
        )
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)
        self.restore_session_check = QCheckBox("Восстанавливать вкладки при запуске браузера")
        self.restore_session_check.setObjectName("SettingsCheck")
        self.restore_session_check.setChecked(bool(self._settings.get("restore_previous_session", True)))
        card_layout.addWidget(self.restore_session_check)
        session_hint = QLabel("Если настройка выключена, браузер будет запускаться с новой стартовой страницей без автоматического восстановления вкладок.")
        session_hint.setObjectName("SettingsHint")
        session_hint.setWordWrap(True)
        card_layout.addWidget(session_hint)

        self.confirm_close_check = QCheckBox(
            "Подтверждать закрытие браузера при нескольких открытых вкладках"
        )
        self.confirm_close_check.setObjectName("SettingsCheck")
        self.confirm_close_check.setChecked(
            bool(self._settings.get("confirm_close_with_multiple_tabs", True))
        )
        card_layout.addWidget(self.confirm_close_check)
        close_hint = QLabel(
            "Перед закрытием SafariWindows спросит подтверждение, если открыто две или более вкладки."
        )
        close_hint.setObjectName("SettingsHint")
        close_hint.setWordWrap(True)
        card_layout.addWidget(close_hint)
        layout.addStretch(1)
        return page

    def _build_appearance_page(self):
        page, layout = self._make_page(
            "Внешний вид",
            "Выберите оформление SafariWindows. Изменение применяется ко всему интерфейсу браузера.",
        )
        card, card_layout = self._make_card(layout)
        title = QLabel("Тема браузера")
        title.setObjectName("SettingsFieldTitle")
        card_layout.addWidget(title)

        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("SettingsCombo")
        self.theme_combo.addItem("Светлая", "light")
        self.theme_combo.addItem("Тёмная", "dark")
        selected = str(self._settings.get("theme", "light"))
        index = self.theme_combo.findData(selected)
        self.theme_combo.setCurrentIndex(index if index >= 0 else 0)
        card_layout.addWidget(self.theme_combo, 0, Qt.AlignmentFlag.AlignLeft)

        hint = QLabel(
            "Тёмная тема меняет панели, вкладки, окна настроек, историю, закладки, загрузки и встроенную стартовую страницу. "
            "Оформление открытых сайтов остаётся под управлением самих сайтов."
        )
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)

        background_card, background_layout = self._make_card(layout)
        background_title = QLabel("Фон стартовой страницы")
        background_title.setObjectName("SettingsFieldTitle")
        background_layout.addWidget(background_title)
        self.start_page_background_combo = QComboBox()
        self.start_page_background_combo.setObjectName("SettingsCombo")
        self._start_page_custom_background = str(
            self._settings.get("start_page_custom_background", "") or ""
        )
        custom_background_available = Path(self._start_page_custom_background).is_file()
        for background_key, background_label in START_PAGE_BACKGROUNDS.items():
            if background_key == "custom" and not custom_background_available:
                continue
            self.start_page_background_combo.addItem(background_label, background_key)
        selected_background = str(self._settings.get("start_page_background", "aurora"))
        background_index = self.start_page_background_combo.findData(selected_background)
        self.start_page_background_combo.setCurrentIndex(background_index if background_index >= 0 else 0)
        background_layout.addWidget(self.start_page_background_combo, 0, Qt.AlignmentFlag.AlignLeft)
        background_hint = QLabel(
            "Фон применяется только к встроенной стартовой странице. Можно выбрать один из пяти встроенных вариантов."
        )
        background_hint.setObjectName("SettingsHint")
        background_hint.setWordWrap(True)
        background_layout.addWidget(background_hint)

        background_actions = QHBoxLayout()
        background_actions.setSpacing(8)
        choose_background_button = QPushButton("Выбрать изображение…")
        choose_background_button.setObjectName("SettingsBrowse")
        choose_background_button.setCursor(Qt.CursorShape.PointingHandCursor)
        choose_background_button.clicked.connect(self.choose_start_page_background)
        background_actions.addWidget(choose_background_button)
        reset_background_button = QPushButton("Сбросить к встроенному")
        reset_background_button.setObjectName("SoftButton")
        reset_background_button.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_background_button.clicked.connect(self.reset_start_page_background)
        background_actions.addWidget(reset_background_button)
        background_actions.addStretch(1)
        background_layout.addLayout(background_actions)

        self.start_page_background_file_label = QLabel(
            Path(self._start_page_custom_background).name
            if self._start_page_custom_background and Path(self._start_page_custom_background).is_file()
            else "Собственное изображение не выбрано"
        )
        self.start_page_background_file_label.setObjectName("SettingsHint")
        self.start_page_background_file_label.setWordWrap(True)
        background_layout.addWidget(self.start_page_background_file_label)

        layout.addStretch(1)
        return page

    def _build_search_page(self):
        page, layout = self._make_page(
            "Поиск",
            "Выберите поисковую систему для адресной строки и стартовой страницы.",
        )
        card, card_layout = self._make_card(layout)
        title = QLabel("Поисковая система по умолчанию")
        title.setObjectName("SettingsFieldTitle")
        card_layout.addWidget(title)
        self.search_engine_combo = QComboBox()
        self.search_engine_combo.setObjectName("SettingsCombo")
        for key, (label, _template) in SEARCH_ENGINES.items():
            self.search_engine_combo.addItem(label, key)
        selected = str(self._settings.get("search_engine", "google"))
        index = self.search_engine_combo.findData(selected)
        self.search_engine_combo.setCurrentIndex(index if index >= 0 else 0)
        card_layout.addWidget(self.search_engine_combo, 0, Qt.AlignmentFlag.AlignLeft)
        hint = QLabel("Настройка применяется и к поиску из адресной строки, и к полю поиска на стартовой странице.")
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_downloads_page(self):
        page, layout = self._make_page(
            "Загрузки",
            "Укажите папку, в которую браузер будет сохранять загруженные файлы.",
        )
        card, card_layout = self._make_card(layout)
        title = QLabel("Папка для загрузок")
        title.setObjectName("SettingsFieldTitle")
        card_layout.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.download_directory_edit = QLineEdit(self._download_directory)
        self.download_directory_edit.setObjectName("SettingsPath")
        self.download_directory_edit.setReadOnly(True)
        row.addWidget(self.download_directory_edit, 1)
        browse = QPushButton("Выбрать…")
        browse.setObjectName("SettingsBrowse")
        browse.clicked.connect(self.choose_download_directory)
        row.addWidget(browse)
        card_layout.addLayout(row)
        hint = QLabel("Новые загрузки будут сохраняться в выбранную папку. Уже скачанные файлы останутся на прежнем месте.")
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_privacy_page(self):
        page, layout = self._make_page(
            "Приватность",
            "Управляйте сохранением локальной истории посещений.",
        )
        card, card_layout = self._make_card(layout)
        self.save_history_check = QCheckBox("Сохранять историю посещений")
        self.save_history_check.setObjectName("SettingsCheck")
        self.save_history_check.setChecked(bool(self._settings.get("save_history", True)))
        card_layout.addWidget(self.save_history_check)
        self.clear_history_exit_check = QCheckBox("Очищать историю при закрытии браузера")
        self.clear_history_exit_check.setObjectName("SettingsCheck")
        self.clear_history_exit_check.setChecked(bool(self._settings.get("clear_history_on_exit", False)))
        card_layout.addWidget(self.clear_history_exit_check)
        hint = QLabel(
            "Эти параметры относятся только к истории посещений SafariWindows. "
            "Они не удаляют cookies, пароли или данные сайтов в профиле WebView2."
        )
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_passwords_page(self):
        page, layout = self._make_page(
            "Пароли",
            "SafariWindows может сохранять данные входа и предлагать их на знакомых сайтах.",
        )
        card, card_layout = self._make_card(layout)
        self.offer_password_save_check = QCheckBox("Предлагать сохранять пароли после входа или регистрации")
        self.offer_password_save_check.setObjectName("SettingsCheck")
        self.offer_password_save_check.setChecked(bool(self._settings.get("offer_password_save", True)))
        card_layout.addWidget(self.offer_password_save_check)

        self.offer_password_autofill_check = QCheckBox("Предлагать использовать сохранённые пароли на сайтах")
        self.offer_password_autofill_check.setObjectName("SettingsCheck")
        self.offer_password_autofill_check.setChecked(bool(self._settings.get("offer_password_autofill", True)))
        card_layout.addWidget(self.offer_password_autofill_check)

        bridge_status = (
            "Автоматическое обнаружение форм доступно."
            if self._password_bridge_supported
            else "Автоматическое обнаружение форм недоступно: обновите пакет qtwebview2 до версии с JS Bridge."
        )
        info = QLabel(
            f"Сохранено записей: {self._password_count}. Пароли хранятся в зашифрованном виде "
            "с помощью защиты Windows DPAPI и доступны только текущей учётной записи Windows. "
            "Автозаполнение требует подтверждения в окне браузера. " + bridge_status
        )
        info.setObjectName("SettingsHint")
        info.setWordWrap(True)
        card_layout.addWidget(info)

        manage = QPushButton("Открыть менеджер паролей…")
        manage.setObjectName("SoftButton")
        manage.setIcon(svg_icon("passwords", "#59677F", 48))
        manage.setIconSize(QSize(17, 17))
        manage.setCursor(Qt.CursorShape.PointingHandCursor)
        if callable(self._password_manager_callback):
            manage.clicked.connect(self._password_manager_callback)
        else:
            manage.setEnabled(False)
        card_layout.addWidget(manage, 0, Qt.AlignmentFlag.AlignLeft)

        security = QLabel(
            "Важно: в этой версии сохраняются обычные HTML-формы входа. Некоторые сайты с нестандартной "
            "авторизацией могут не распознаваться. Браузер не сохраняет пароли с обычных HTTP-сайтов "
            "(кроме localhost)."
        )
        security.setObjectName("SettingsHint")
        security.setWordWrap(True)
        layout.addWidget(security)
        layout.addStretch(1)
        return page

    def _build_updates_page(self):
        page, layout = self._make_page(
            "Обновления",
            "Проверяйте новые версии SafariWindows и устанавливайте их прямо из браузера.",
        )
        card, card_layout = self._make_card(layout)

        version_title = QLabel("Текущая версия")
        version_title.setObjectName("SettingsFieldTitle")
        card_layout.addWidget(version_title)

        version_value = QLabel(f"SafariWindows {APP_VERSION}")
        version_value.setObjectName("SettingsPageTitle")
        card_layout.addWidget(version_value)

        self.update_status_label = QLabel(
            self._update_manager.status_text
            if self._update_manager is not None
            else "Служба обновлений не инициализирована."
        )
        self.update_status_label.setObjectName("SettingsHint")
        self.update_status_label.setWordWrap(True)
        card_layout.addWidget(self.update_status_label)

        check_button = QPushButton("Проверить обновления")
        check_button.setObjectName("PrimaryButton")
        check_button.setCursor(Qt.CursorShape.PointingHandCursor)
        check_button.setIcon(svg_icon("reload", "#FFFFFF", 48))
        check_button.setIconSize(QSize(16, 16))
        check_button.setEnabled(self._update_manager is not None)
        if self._update_manager is not None:
            self._update_manager.statusChanged.connect(self.update_status_label.setText)
            check_button.clicked.connect(self._update_manager.check_for_updates)
        card_layout.addWidget(check_button, 0, Qt.AlignmentFlag.AlignLeft)

        details = QLabel(
            "Обновления будут распространяться через GitHub Releases. "
            "Перед запуском установщика браузер проверит SHA-256 загруженного файла. "
            "Настройки, закладки, история, сессии и хранилище паролей будут храниться "
            "отдельно от файлов программы."
        )
        details.setObjectName("SettingsHint")
        details.setWordWrap(True)
        layout.addWidget(details)
        layout.addStretch(1)
        return page

    def choose_start_page_background(self):
        selected, _filter = QFileDialog.getOpenFileName(
            self,
            "Выберите фоновое изображение",
            str(Path.home()),
            "Изображения (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not selected:
            return

        source_pixmap = QPixmap(selected)
        if source_pixmap.isNull():
            show_safari_message(
                self,
                "Не удалось открыть изображение",
                "Выберите корректный файл PNG, JPG, JPEG, BMP или WEBP.",
                "warning",
            )
            return

        scaled = source_pixmap.scaled(
            QSize(1920, 1200),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        buffer = QBuffer()
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            show_safari_message(self, "Ошибка", "Не удалось подготовить изображение.", "error")
            return

        try:
            if not scaled.save(buffer, "JPEG", 88):
                show_safari_message(self, "Ошибка", "Не удалось обработать выбранное изображение.", "error")
                return
            image_bytes = bytes(buffer.data())
        finally:
            buffer.close()

        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            image_digest = hashlib.sha256(image_bytes).hexdigest()[:16]
            target = DATA_DIR / f"start_page_custom_background_{image_digest}.jpg"
            temporary = target.with_name(target.name + ".tmp")
            temporary.write_bytes(image_bytes)
            temporary.replace(target)
        except OSError as error:
            show_safari_message(
                self,
                "Не удалось сохранить изображение",
                f"Проверьте доступ к папке данных SafariWindows.\\n\\n{error}",
                "error",
            )
            return

        self._start_page_custom_background = str(target)
        custom_index = self.start_page_background_combo.findData("custom")
        if custom_index < 0:
            self.start_page_background_combo.addItem("Собственное изображение", "custom")
            custom_index = self.start_page_background_combo.findData("custom")
        self.start_page_background_combo.setCurrentIndex(custom_index)
        self.start_page_background_file_label.setText(target.name)

    def reset_start_page_background(self):
        aurora_index = self.start_page_background_combo.findData("aurora")
        if aurora_index >= 0:
            self.start_page_background_combo.setCurrentIndex(aurora_index)

    def choose_download_directory(self):
        current = self.download_directory_edit.text().strip() or str(Path.home())
        selected = QFileDialog.getExistingDirectory(
            self,
            "Выберите папку для загрузок",
            current,
        )
        if selected:
            self.download_directory_edit.setText(selected)

    def get_settings(self):
        return {
            "home_page": self.home_page_edit.text().strip(),
            "search_engine": str(self.search_engine_combo.currentData() or "google"),
            "download_directory": self.download_directory_edit.text().strip(),
            "save_history": self.save_history_check.isChecked(),
            "clear_history_on_exit": self.clear_history_exit_check.isChecked(),
            "restore_previous_session": self.restore_session_check.isChecked(),
            "confirm_close_with_multiple_tabs": self.confirm_close_check.isChecked(),
            "theme": str(self.theme_combo.currentData() or "light"),
            "start_page_background": str(self.start_page_background_combo.currentData() or "aurora"),
            "start_page_custom_background": self._start_page_custom_background,
            "offer_password_save": self.offer_password_save_check.isChecked(),
            "offer_password_autofill": self.offer_password_autofill_check.isChecked(),
        }


# ==========================================
# PASSWORD MANAGER — WINDOWS DPAPI VAULT
# ==========================================

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


class PasswordVaultError(Exception):
    pass


class WindowsDPAPI:
    """Encrypt/decrypt bytes for the current Windows user with DPAPI."""

    CRYPTPROTECT_UI_FORBIDDEN = 0x1

    @staticmethod
    def _input_blob(data):
        raw = bytes(data)
        if not raw:
            raw = b"\x00"
            length = 0
        else:
            length = len(raw)
        buffer = ctypes.create_string_buffer(raw, len(raw))
        blob = _DATA_BLOB(
            length,
            ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)),
        )
        return blob, buffer

    @classmethod
    def protect(cls, data):
        if sys.platform != "win32":
            raise PasswordVaultError("Шифрование паролей доступно только в Windows.")
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR,
            ctypes.POINTER(_DATA_BLOB), ctypes.c_void_p, ctypes.c_void_p,
            wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
        ]
        crypt32.CryptProtectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p

        source, source_buffer = cls._input_blob(data)
        output = _DATA_BLOB()
        ok = crypt32.CryptProtectData(
            ctypes.byref(source), "SafariWindows password vault",
            None, None, None, cls.CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output),
        )
        if not ok:
            raise PasswordVaultError(
                f"Windows не смогла зашифровать хранилище (код {ctypes.get_last_error()})."
            )
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(output.pbData, ctypes.c_void_p))
            del source_buffer

    @classmethod
    def unprotect(cls, encrypted):
        if sys.platform != "win32":
            raise PasswordVaultError("Расшифровка паролей доступна только в Windows.")
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(_DATA_BLOB), ctypes.c_void_p, ctypes.c_void_p,
            wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
        ]
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p

        source, source_buffer = cls._input_blob(encrypted)
        output = _DATA_BLOB()
        description = wintypes.LPWSTR()
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(source), ctypes.byref(description),
            None, None, None, cls.CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(output),
        )
        if not ok:
            raise PasswordVaultError(
                "Не удалось расшифровать хранилище. Оно привязано к учётной записи Windows, "
                f"под которой было создано (код {ctypes.get_last_error()})."
            )
        try:
            return ctypes.string_at(output.pbData, output.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(output.pbData, ctypes.c_void_p))
            if description:
                kernel32.LocalFree(ctypes.cast(description, ctypes.c_void_p))
            del source_buffer


class PasswordVault:
    HEADER = b"SWPV1\x00"

    def __init__(self, path):
        self.path = Path(path)
        self.entries = []
        self.available = sys.platform == "win32"
        self.error = "" if self.available else "Хранилище паролей поддерживается только в Windows."
        if self.available:
            self.load()

    @staticmethod
    def _clean_entry(entry):
        if not isinstance(entry, dict):
            return None
        try:
            parsed = urlparse(str(entry.get("url", "")))
            host = (parsed.hostname or "").lower().rstrip(".")
            if not host:
                return None
            username = str(entry.get("username", ""))[:512]
            password = str(entry.get("password", ""))
            if not password:
                return None
            return {
                "id": str(entry.get("id") or uuid.uuid4().hex),
                "url": str(entry.get("url", ""))[:2048],
                "host": host,
                "title": str(entry.get("title", ""))[:300],
                "username": username,
                "password": password,
                "created_at": str(entry.get("created_at") or datetime.now().isoformat(timespec="seconds")),
                "updated_at": str(entry.get("updated_at") or datetime.now().isoformat(timespec="seconds")),
            }
        except (TypeError, ValueError):
            return None

    def load(self):
        if not self.path.exists():
            self.entries = []
            return
        try:
            raw = self.path.read_bytes()
            if not raw.startswith(self.HEADER):
                raise PasswordVaultError("Файл хранилища имеет неизвестный формат.")
            payload = WindowsDPAPI.unprotect(raw[len(self.HEADER):])
            data = json.loads(payload.decode("utf-8"))
            entries = data.get("entries", []) if isinstance(data, dict) else []
            self.entries = [clean for clean in (self._clean_entry(item) for item in entries) if clean]
            self.available = True
            self.error = ""
        except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError, PasswordVaultError) as error:
            self.available = False
            self.error = str(error)
            self.entries = []

    def save(self):
        if not self.available:
            raise PasswordVaultError(self.error or "Хранилище паролей недоступно.")
        payload = json.dumps(
            {"version": 1, "entries": self.entries},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        encrypted = self.HEADER + WindowsDPAPI.protect(payload)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            temporary.write_bytes(encrypted)
            temporary.replace(self.path)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    @staticmethod
    def is_allowed_url(url):
        try:
            parsed = urlparse(str(url or ""))
            host = (parsed.hostname or "").lower().rstrip(".")
            if parsed.scheme.lower() == "https" and host:
                return True
            return parsed.scheme.lower() == "http" and host in ("localhost", "127.0.0.1", "::1")
        except ValueError:
            return False

    @staticmethod
    def host_for_url(url):
        try:
            return (urlparse(str(url or "")).hostname or "").lower().rstrip(".")
        except ValueError:
            return ""

    def entries_for_url(self, url):
        host = self.host_for_url(url)
        if not host or not self.available:
            return []
        return [dict(item) for item in self.entries if item.get("host") == host]

    def get_password(self, entry_id, url):
        host = self.host_for_url(url)
        if not host or not self.available:
            return ""
        for entry in self.entries:
            if entry.get("id") == str(entry_id) and entry.get("host") == host:
                return str(entry.get("password", ""))
        return ""

    def find(self, url, username):
        host = self.host_for_url(url)
        username = str(username or "")
        for entry in self.entries:
            if entry.get("host") == host and entry.get("username", "") == username:
                return dict(entry)
        return None

    def upsert(self, url, username, password, title=""):
        if not self.available:
            raise PasswordVaultError(self.error or "Хранилище паролей недоступно.")
        if not self.is_allowed_url(url):
            raise PasswordVaultError("Для сохранения пароля нужен HTTPS-сайт (или localhost).")
        username = str(username or "").strip()[:512]
        password = str(password or "")
        if not password:
            raise PasswordVaultError("Пароль пустой — сохранять нечего.")
        host = self.host_for_url(url)
        now = datetime.now().isoformat(timespec="seconds")
        previous_entries = [dict(item) for item in self.entries]
        existing = self.find(url, username)
        if existing:
            for entry in self.entries:
                if entry.get("id") == existing.get("id"):
                    entry.update({
                        "url": str(url)[:2048],
                        "title": str(title or entry.get("title", ""))[:300],
                        "password": password,
                        "updated_at": now,
                    })
                    break
        else:
            self.entries.append({
                "id": uuid.uuid4().hex,
                "url": str(url)[:2048],
                "host": host,
                "title": str(title or host)[:300],
                "username": username,
                "password": password,
                "created_at": now,
                "updated_at": now,
            })
        try:
            self.save()
        except Exception:
            self.entries = previous_entries
            raise

    def update_entry(self, entry_id, url, username, password, title=""):
        if not self.available:
            raise PasswordVaultError(self.error or "Хранилище паролей недоступно.")
        if not self.is_allowed_url(url):
            raise PasswordVaultError("Для сохранения пароля нужен HTTPS-сайт (или localhost).")
        username = str(username or "").strip()[:512]
        password = str(password or "")
        if not password:
            raise PasswordVaultError("Пароль пустой — сохранять нечего.")
        host = self.host_for_url(url)
        for item in self.entries:
            if item.get("id") != str(entry_id) and item.get("host") == host and item.get("username", "") == username:
                raise PasswordVaultError("Для этого сайта уже существует запись с таким логином.")
        for index, item in enumerate(self.entries):
            if item.get("id") == str(entry_id):
                original = dict(item)
                self.entries[index].update({
                    "url": str(url)[:2048],
                    "host": host,
                    "title": str(title or host)[:300],
                    "username": username,
                    "password": password,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                })
                try:
                    self.save()
                except Exception:
                    self.entries[index] = original
                    raise
                return True
        return False

    def delete(self, entry_id):
        if not self.available:
            raise PasswordVaultError(self.error or "Хранилище паролей недоступно.")
        previous_entries = [dict(item) for item in self.entries]
        old_count = len(self.entries)
        self.entries = [entry for entry in self.entries if entry.get("id") != str(entry_id)]
        if len(self.entries) != old_count:
            try:
                self.save()
            except Exception:
                self.entries = previous_entries
                raise
            return True
        return False


class PasswordSaveDialog(MacDialog):
    """Explicit native consent prompt for saving a submitted login."""

    def __init__(self, url, username, password, title="", parent=None):
        host = PasswordVault.host_for_url(url) or "этот сайт"
        super().__init__("Сохранить пароль?", parent, allow_maximize=False)
        self.setMinimumWidth(450)
        self.content_layout.setContentsMargins(22, 18, 22, 18)

        headline = QLabel(f"Сохранить данные для входа на {host}?")
        headline.setObjectName("SettingsPageTitle")
        headline.setWordWrap(True)
        self.content_layout.addWidget(headline)

        detail = QLabel("SafariWindows будет хранить пароль в зашифрованном хранилище Windows.")
        detail.setObjectName("SettingsHint")
        detail.setWordWrap(True)
        self.content_layout.addWidget(detail)

        form = QFormLayout()
        form.setSpacing(9)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.username_edit = QLineEdit(str(username or ""))
        self.username_edit.setObjectName("SettingsPath")
        form.addRow("Логин", self.username_edit)

        self.password_edit = QLineEdit(str(password or ""))
        self.password_edit.setObjectName("SettingsPath")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Пароль", self.password_edit)
        self.content_layout.addLayout(form)

        self.show_password_check = QCheckBox("Показать пароль")
        self.show_password_check.setObjectName("SettingsCheck")
        self.show_password_check.toggled.connect(
            lambda checked: self.password_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        self.content_layout.addWidget(self.show_password_check)

        footer = QHBoxLayout()
        footer.addStretch(1)
        skip = QPushButton("Не сохранять")
        skip.setObjectName("SoftButton")
        skip.clicked.connect(self.reject)
        save = QPushButton("Сохранить пароль")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self.accept)
        footer.addWidget(skip)
        footer.addWidget(save)
        self.content_layout.addLayout(footer)
        self.setStyleSheet(DIALOG_STYLE)
        self.adjustSize()

    def credentials(self):
        return self.username_edit.text().strip(), self.password_edit.text()


class PasswordEditorDialog(MacDialog):
    def __init__(self, url="", username="", password="", parent=None):
        super().__init__("Добавить пароль", parent, allow_maximize=False)
        self.setMinimumWidth(480)
        self.content_layout.setContentsMargins(22, 18, 22, 18)

        form = QFormLayout()
        form.setSpacing(10)
        self.url_edit = QLineEdit(str(url or ""))
        self.url_edit.setObjectName("SettingsPath")
        self.url_edit.setPlaceholderText("https://example.com")
        form.addRow("Адрес сайта", self.url_edit)

        self.username_edit = QLineEdit(str(username or ""))
        self.username_edit.setObjectName("SettingsPath")
        form.addRow("Логин", self.username_edit)

        self.password_edit = QLineEdit(str(password or ""))
        self.password_edit.setObjectName("SettingsPath")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Пароль", self.password_edit)
        self.content_layout.addLayout(form)

        self.show_password_check = QCheckBox("Показать пароль")
        self.show_password_check.setObjectName("SettingsCheck")
        self.show_password_check.toggled.connect(
            lambda checked: self.password_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        self.content_layout.addWidget(self.show_password_check)

        hint = QLabel("Сохраняются только HTTPS-адреса и локальные адреса localhost.")
        hint.setObjectName("SettingsHint")
        hint.setWordWrap(True)
        self.content_layout.addWidget(hint)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SoftButton")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Сохранить")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self.accept)
        footer.addWidget(cancel)
        footer.addWidget(save)
        self.content_layout.addLayout(footer)
        self.setStyleSheet(DIALOG_STYLE)
        self.adjustSize()

    def values(self):
        return (
            self.url_edit.text().strip(),
            self.username_edit.text().strip(),
            self.password_edit.text(),
        )


PASSWORD_MANAGER_STYLE = """
QListWidget#PasswordList {
    background: #FFFFFF; border: 1px solid #D8D8DE; border-radius: 8px;
    color: #303034; padding: 5px; outline: none;
}
QListWidget#PasswordList::item { min-height: 42px; padding: 7px 9px; border-radius: 6px; }
QListWidget#PasswordList::item:selected { background: #EAF2FF; color: #1D1D1F; }
QLineEdit#PasswordSecret { min-height: 30px; padding: 5px 9px; }
"""


class PasswordFillDialog(MacDialog):
    """Native account picker and approval before a saved secret is inserted."""

    def __init__(self, url, entries, parent=None):
        host = PasswordVault.host_for_url(url) or "этот сайт"
        self.entries = [dict(item) for item in entries if isinstance(item, dict)]
        super().__init__("Использовать сохранённый пароль?", parent, allow_maximize=False)
        self.setMinimumWidth(445)
        self.content_layout.setContentsMargins(22, 18, 22, 18)

        headline = QLabel(f"Заполнить форму входа на {host}?")
        headline.setObjectName("SettingsPageTitle")
        headline.setWordWrap(True)
        self.content_layout.addWidget(headline)

        detail = QLabel(
            "Выберите учётную запись. Пароль будет передан странице только "
            "после нажатия кнопки «Заполнить»."
        )
        detail.setObjectName("SettingsHint")
        detail.setWordWrap(True)
        self.content_layout.addWidget(detail)

        if len(self.entries) > 1:
            self.account_combo = QComboBox()
            self.account_combo.setObjectName("SettingsCombo")
            for entry in self.entries:
                self.account_combo.addItem(
                    entry.get("username", "") or "Без логина",
                    entry.get("id", ""),
                )
            self.content_layout.addWidget(self.account_combo)
        else:
            self.account_combo = None
            username = self.entries[0].get("username", "") if self.entries else ""
            account = QLabel("Учётная запись: " + (username or "Без логина"))
            account.setObjectName("SettingsFieldTitle")
            account.setWordWrap(True)
            self.content_layout.addWidget(account)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SoftButton")
        cancel.clicked.connect(self.reject)
        fill = QPushButton("Заполнить")
        fill.setObjectName("PrimaryButton")
        fill.clicked.connect(self.accept)
        footer.addWidget(cancel)
        footer.addWidget(fill)
        self.content_layout.addLayout(footer)
        self.setStyleSheet(DIALOG_STYLE)
        self.adjustSize()

    def selected_entry(self):
        if not self.entries:
            return None
        if self.account_combo is None:
            return dict(self.entries[0])
        selected_id = str(self.account_combo.currentData() or "")
        return next((dict(item) for item in self.entries if item.get("id") == selected_id), None)


class PasswordManagerDialog(MacDialog):
    def __init__(self, manager, parent=None):
        super().__init__("Менеджер паролей", parent, allow_maximize=False)
        self.manager = manager
        self.setMinimumSize(700, 500)
        self.resize(760, 540)
        self.content_layout.setContentsMargins(18, 15, 18, 15)
        self.content_layout.setSpacing(11)

        intro = QLabel("Сохранённые данные для входа на сайтах. Пароли скрыты, пока вы не включите просмотр.")
        intro.setObjectName("SettingsHint")
        intro.setWordWrap(True)
        self.content_layout.addWidget(intro)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.password_list = QListWidget()
        self.password_list.setObjectName("PasswordList")
        self.password_list.setMinimumWidth(270)
        body.addWidget(self.password_list, 1)

        detail_panel = QFrame()
        detail_panel.setObjectName("SettingsCard")
        detail = QVBoxLayout(detail_panel)
        detail.setContentsMargins(14, 13, 14, 13)
        detail.setSpacing(9)

        self.site_label = QLabel("Выберите запись")
        self.site_label.setObjectName("SettingsPageTitle")
        self.site_label.setWordWrap(True)
        detail.addWidget(self.site_label)

        self.username_label = QLabel("Логин")
        self.username_label.setObjectName("SettingsFieldTitle")
        detail.addWidget(self.username_label)
        self.username_value = QLineEdit()
        self.username_value.setReadOnly(True)
        self.username_value.setObjectName("PasswordSecret")
        detail.addWidget(self.username_value)

        self.password_label = QLabel("Пароль")
        self.password_label.setObjectName("SettingsFieldTitle")
        detail.addWidget(self.password_label)
        self.password_value = QLineEdit()
        self.password_value.setReadOnly(True)
        self.password_value.setObjectName("PasswordSecret")
        self.password_value.setEchoMode(QLineEdit.EchoMode.Password)
        detail.addWidget(self.password_value)

        self.reveal_check = QCheckBox("Показать пароль")
        self.reveal_check.setObjectName("SettingsCheck")
        self.reveal_check.toggled.connect(
            lambda checked: self.password_value.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        detail.addWidget(self.reveal_check)
        detail.addStretch(1)

        self.updated_label = QLabel("")
        self.updated_label.setObjectName("SettingsHint")
        self.updated_label.setWordWrap(True)
        detail.addWidget(self.updated_label)
        body.addWidget(detail_panel, 1)
        self.content_layout.addLayout(body, 1)

        actions = QHBoxLayout()
        self.add_button = QPushButton("Добавить вручную")
        self.add_button.setObjectName("SoftButton")
        self.add_button.clicked.connect(self.add_manual)
        self.edit_button = QPushButton("Изменить")
        self.edit_button.setObjectName("SoftButton")
        self.edit_button.clicked.connect(self.edit_selected)
        self.delete_button = QPushButton("Удалить запись")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.clicked.connect(self.delete_selected)
        actions.addWidget(self.add_button)
        actions.addStretch(1)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        self.content_layout.addLayout(actions)

        footer = QHBoxLayout()
        footer.addStretch(1)
        close_button = QPushButton("Закрыть")
        close_button.setObjectName("PrimaryButton")
        close_button.clicked.connect(self.accept)
        footer.addWidget(close_button)
        self.content_layout.addLayout(footer)

        self.password_list.currentItemChanged.connect(self.show_selected)
        self.setStyleSheet(DIALOG_STYLE + PASSWORD_MANAGER_STYLE)
        self.refresh_list()

    def refresh_list(self, selected_id=None):
        self.password_list.clear()
        entries = self.manager.vault.entries if self.manager.vault.available else []
        for entry in sorted(entries, key=lambda item: (item.get("host", ""), item.get("username", ""))):
            label = f"{entry.get('host', '')}\n{entry.get('username', '') or 'Без логина'}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, dict(entry))
            item.setSizeHint(QSize(0, 55))
            self.password_list.addItem(item)
            if selected_id and entry.get("id") == selected_id:
                self.password_list.setCurrentItem(item)
        if self.password_list.count() and self.password_list.currentRow() < 0:
            self.password_list.setCurrentRow(0)
        if not self.password_list.count():
            self.site_label.setText("Пока нет сохранённых паролей")
            self.username_value.clear()
            self.password_value.clear()
            self.updated_label.setText(self.manager.vault.error if not self.manager.vault.available else "После входа на сайт браузер предложит сохранить пароль.")
        self.delete_button.setEnabled(self.password_list.count() > 0)
        self.edit_button.setEnabled(self.password_list.count() > 0)

    def show_selected(self, current, _previous=None):
        if current is None:
            return
        entry = current.data(Qt.ItemDataRole.UserRole) or {}
        self.site_label.setText(entry.get("host", "Сайт"))
        self.username_value.setText(entry.get("username", ""))
        self.password_value.setText(entry.get("password", ""))
        self.reveal_check.setChecked(False)
        self.updated_label.setText("Изменено: " + str(entry.get("updated_at", "—")))

    def add_manual(self):
        dialog = PasswordEditorDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        url, username, password = dialog.values()
        try:
            self.manager.vault.upsert(url, username, password, self.manager.site_title(url))
        except (PasswordVaultError, OSError) as error:
            show_safari_message(self, "Не удалось сохранить пароль", str(error), "error")
            return
        self.refresh_list()

    def edit_selected(self):
        item = self.password_list.currentItem()
        if item is None:
            return
        entry = item.data(Qt.ItemDataRole.UserRole) or {}
        dialog = PasswordEditorDialog(
            entry.get("url", ""),
            entry.get("username", ""),
            entry.get("password", ""),
            self,
        )
        dialog.setWindowTitle("Изменить сохранённый пароль")
        dialog.dialog_title_bar.title_label.setText("Изменить пароль")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        url, username, password = dialog.values()
        try:
            self.manager.vault.update_entry(
                entry.get("id", ""), url, username, password,
                self.manager.site_title(url),
            )
        except (PasswordVaultError, OSError) as error:
            show_safari_message(self, "Не удалось изменить пароль", str(error), "error")
            return
        self.refresh_list(selected_id=entry.get("id"))

    def delete_selected(self):
        item = self.password_list.currentItem()
        if item is None:
            return
        entry = item.data(Qt.ItemDataRole.UserRole) or {}
        if not ask_safari_confirmation(
            self, "Удалить пароль?",
            f"Удалить сохранённые данные для {entry.get('host', 'этого сайта')}? Это действие нельзя отменить.",
        ):
            return
        try:
            self.manager.vault.delete(entry.get("id", ""))
        except (PasswordVaultError, OSError) as error:
            show_safari_message(self, "Не удалось удалить пароль", str(error), "error")
            return
        self.refresh_list()


class PasswordManager(QObject):
    save_prompt_requested = Signal(str, str, str, str)
    fill_prompt_requested = Signal(str, str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.bridge_supported = DictJsBridge is not None
        self.vault = PasswordVault(PASSWORD_VAULT_FILE)
        self.save_prompt_requested.connect(self._show_save_prompt)
        self.fill_prompt_requested.connect(self._show_fill_prompt)

    def count(self):
        return len(self.vault.entries) if self.vault.available else 0

    @staticmethod
    def site_title(url):
        return PasswordVault.host_for_url(url) or str(url or "")

    def has_saved_logins(self, url):
        settings = getattr(self.parent_window, "settings", {}) or {}
        if not settings.get("offer_password_autofill", True):
            return False
        return bool(self.vault.entries_for_url(url))

    def request_fill_from_page(self, url, title, fill_callback):
        settings = getattr(self.parent_window, "settings", {}) or {}
        if not settings.get("offer_password_autofill", True):
            return False
        if not PasswordVault.is_allowed_url(url) or not self.vault.entries_for_url(url):
            return False
        self.fill_prompt_requested.emit(str(url), str(title or ""), fill_callback)
        return True

    def _show_fill_prompt(self, url, title, fill_callback):
        settings = getattr(self.parent_window, "settings", {}) or {}
        if not settings.get("offer_password_autofill", True) or not self.vault.available:
            return
        entries = self.vault.entries_for_url(url)
        if not entries:
            return
        dialog = PasswordFillDialog(url, entries, self.parent_window)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        # The password is never returned to page JavaScript. It is sent to the
        # tab only after a native Qt confirmation by the user.
        entry = dialog.selected_entry()
        if not entry:
            return
        password = self.vault.get_password(entry.get("id", ""), url)
        if password:
            try:
                fill_callback(entry.get("username", ""), password)
            except (RuntimeError, TypeError, AttributeError) as error:
                print("Password autofill error:", error)

    def request_save_from_page(self, url, title, username, password):
        settings = getattr(self.parent_window, "settings", {}) or {}
        if not settings.get("offer_password_save", True):
            return False
        if not PasswordVault.is_allowed_url(url) or not str(password or ""):
            return False
        self.save_prompt_requested.emit(str(url), str(title or ""), str(username or ""), str(password))
        return True

    def _show_save_prompt(self, url, title, username, password):
        settings = getattr(self.parent_window, "settings", {}) or {}
        if not settings.get("offer_password_save", True) or not self.vault.available:
            return
        existing = self.vault.find(url, username)
        dialog = PasswordSaveDialog(url, username, password, title, self.parent_window)
        if existing:
            dialog.dialog_title_bar.title_label.setText("Обновить пароль?")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        edited_username, edited_password = dialog.credentials()
        try:
            self.vault.upsert(url, edited_username, edited_password, title or self.site_title(url))
        except (PasswordVaultError, OSError) as error:
            show_safari_message(self.parent_window, "Не удалось сохранить пароль", str(error), "error")


class PasswordJsBridge:
    """Per-tab bridge; all secret lookups are restricted to the current site host."""

    def __init__(self, manager, current_url, current_title, fill_callback):
        self.manager = manager
        self.current_url = current_url
        self.current_title = current_title
        self.fill_callback = fill_callback
        self.bridge = None
        if DictJsBridge is None:
            return
        self.bridge = DictJsBridge()

        @self.bridge.bind_js_api_func
        def has_saved_logins():
            # The webpage learns only whether a vault entry exists for this
            # host. Usernames, entry identifiers and passwords stay native.
            return self.manager.has_saved_logins(self.current_url())

        @self.bridge.bind_js_api_func
        def request_fill():
            page_url = self.current_url()
            expected_host = PasswordVault.host_for_url(page_url)

            def apply_after_approval(username, password):
                # Do not fill if the tab navigated to another host while the
                # native account picker was open.
                if expected_host and PasswordVault.host_for_url(self.current_url()) == expected_host:
                    self.fill_callback(username, password)

            return self.manager.request_fill_from_page(
                page_url, self.current_title(), apply_after_approval
            )

        @self.bridge.bind_js_api_func
        def request_save(payload_json):
            try:
                payload = json.loads(str(payload_json or "{}"))
                if not isinstance(payload, dict):
                    return False
                return self.manager.request_save_from_page(
                    self.current_url(),
                    self.current_title(),
                    str(payload.get("username", "")),
                    str(payload.get("password", "")),
                )
            except (ValueError, TypeError):
                return False


PASSWORD_HELPERS_SCRIPT = r"""(() => {
    try {
        if (window.__safariWindowsPasswordHelperInstalled) return;
        const api = window.qtwebview && window.qtwebview.api;
        if (!api) return;
        window.__safariWindowsPasswordHelperInstalled = true;

        const visible = (element) => !!element && element.getClientRects().length > 0 &&
            getComputedStyle(element).visibility !== 'hidden' &&
            getComputedStyle(element).display !== 'none';

        const findPasswordInput = (form) => {
            const fields = Array.from((form || document).querySelectorAll('input[type="password"]'));
            return fields.find(visible) || fields[0] || null;
        };

        const findUsernameInput = (form) => {
            const fields = Array.from((form || document).querySelectorAll('input:not([type="password"]), input[type="email"]'))
                .filter((field) => visible(field) && !field.disabled && !field.readOnly);
            const score = (field) => {
                const hint = ((field.autocomplete || '') + ' ' + (field.name || '') + ' ' + (field.id || '') + ' ' + (field.type || '')).toLowerCase();
                if (/username|user-name|login|email|e-mail|account/.test(hint)) return 5;
                if (field.type === 'email') return 4;
                if (field.type === 'text') return 2;
                return 0;
            };
            return fields.sort((a, b) => score(b) - score(a))[0] || null;
        };

        let lastSubmitAt = 0;
        document.addEventListener('submit', (event) => {
            try {
                const form = event.target;
                if (!(form instanceof HTMLFormElement)) return;
                const passwordField = findPasswordInput(form);
                if (!passwordField || !passwordField.value) return;
                const usernameField = findUsernameInput(form);
                const payload = {
                    username: usernameField ? String(usernameField.value || '') : '',
                    password: String(passwordField.value || '')
                };
                const now = Date.now();
                if (now - lastSubmitAt < 1200) return;
                lastSubmitAt = now;
                const result = api.request_save(JSON.stringify(payload));
                if (result && typeof result.catch === 'function') result.catch(() => {});
            } catch (_) {}
        }, true);

        let suggestionShown = false;
        const showSavedLoginSuggestions = async () => {
            if (suggestionShown || !document.querySelector('input[type="password"]')) return;
            suggestionShown = true;
            try {
                const hasSaved = await api.has_saved_logins();
                if (!hasSaved) return;
                const card = document.createElement('div');
                card.setAttribute('role', 'dialog');
                card.setAttribute('aria-label', 'Сохранённые пароли SafariWindows');
                card.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483647;max-width:320px;min-width:240px;padding:13px;background:#fff;color:#202124;border:1px solid #d9dce2;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.22);font:13px Segoe UI,Arial,sans-serif;';
                const heading = document.createElement('div');
                heading.textContent = 'Сохранённые пароли';
                heading.style.cssText = 'font-weight:600;margin-bottom:8px;';
                card.appendChild(heading);
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = 'Выбрать сохранённую учётную запись';
                button.style.cssText = 'display:block;width:100%;text-align:left;padding:8px 9px;margin:4px 0;border:0;border-radius:7px;background:#f1f3f6;color:#202124;cursor:pointer;';
                button.addEventListener('click', () => {
                    try {
                        const result = api.request_fill();
                        if (result && typeof result.catch === 'function') result.catch(() => {});
                        card.remove();
                    } catch (_) {}
                });
                card.appendChild(button);
                const close = document.createElement('button');
                close.type = 'button';
                close.textContent = 'Закрыть';
                close.style.cssText = 'margin-top:5px;padding:5px 8px;border:0;background:transparent;color:#5f6368;cursor:pointer;';
                close.addEventListener('click', () => card.remove());
                card.appendChild(close);
                (document.body || document.documentElement).appendChild(card);
            } catch (_) {}
        };

        const observer = new MutationObserver(() => {
            if (!suggestionShown && document.querySelector('input[type="password"]')) {
                observer.disconnect();
                setTimeout(showSavedLoginSuggestions, 150);
            }
        });
        observer.observe(document.documentElement, { childList: true, subtree: true });
        if (document.querySelector('input[type="password"]')) setTimeout(showSavedLoginSuggestions, 250);
    } catch (_) {}
})();"""

# ==========================================
# SESSION MANAGER AND CRASH RECOVERY DIALOGS
# ==========================================

SESSION_MANAGER_STYLE = """
QTabWidget#SessionLists::pane {
    border: 1px solid #E1E1E6;
    background: #FFFFFF;
    border-radius: 8px;
    top: -1px;
}
QTabWidget#SessionLists QTabBar::tab {
    background: #ECECF0;
    color: #68686E;
    padding: 8px 15px;
    margin-right: 4px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-size: 11px;
}
QTabWidget#SessionLists QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1D1D1F;
    border: 1px solid #E1E1E6;
    border-bottom: 1px solid #FFFFFF;
}
QListWidget#SessionList {
    background: #FFFFFF;
    border: none;
    outline: none;
    padding: 8px;
    color: #303034;
}
QListWidget#SessionList::item {
    min-height: 48px;
    padding: 8px 11px;
    border-radius: 8px;
    border: 1px solid transparent;
}
QListWidget#SessionList::item:hover { background: #F5F5F7; }
QListWidget#SessionList::item:selected {
    background: #EAF2FF;
    color: #1D1D1F;
    border: 1px solid #C8DAF8;
}
QLineEdit#SessionName {
    min-height: 25px;
    padding: 6px 10px;
}
"""


class SessionManagerDialog(MacDialog):
    """Manage named and recently closed browser tab sessions."""

    def __init__(self, session_data, current_session, parent=None):
        super().__init__("Сессии", parent, allow_maximize=False)
        self.setMinimumSize(710, 540)
        self.resize(760, 570)
        source = session_data or {}
        self.data = {
            "saved_sessions": [dict(item) for item in source.get("saved_sessions", [])],
            "recent_sessions": [dict(item) for item in source.get("recent_sessions", [])],
        }
        self.current_session = dict(current_session or {})
        self.selected_session = None

        heading = QLabel("Сохранённые сессии")
        heading.setObjectName("DialogHeading")
        self.content_layout.addWidget(heading)
        subtitle = QLabel("Сохраняйте наборы вкладок и возвращайтесь к ним в любой момент.")
        subtitle.setObjectName("DialogSubtitle")
        subtitle.setWordWrap(True)
        self.content_layout.addWidget(subtitle)

        save_row = QHBoxLayout()
        save_row.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("SessionName")
        self.name_edit.setPlaceholderText("Название новой сессии, например «Работа»")
        save_row.addWidget(self.name_edit, 1)
        self.save_button = QPushButton("Сохранить текущую")
        self.save_button.setObjectName("PrimaryButton")
        self.save_button.clicked.connect(self.save_current_session)
        save_row.addWidget(self.save_button)
        self.content_layout.addLayout(save_row)

        self.pages = QTabWidget()
        self.pages.setObjectName("SessionLists")
        self.saved_list = self._create_list()
        self.recent_list = self._create_list()
        self.pages.addTab(self.saved_list, "Сохранённые")
        self.pages.addTab(self.recent_list, "Недавние")
        self.content_layout.addWidget(self.pages, 1)

        actions = QHBoxLayout()
        self.open_button = QPushButton("Открыть")
        self.open_button.setObjectName("PrimaryButton")
        self.open_button.clicked.connect(self.open_selected)
        actions.addWidget(self.open_button)
        self.rename_button = QPushButton("Переименовать")
        self.rename_button.setObjectName("SoftButton")
        self.rename_button.clicked.connect(self.rename_selected)
        actions.addWidget(self.rename_button)
        self.delete_button = QPushButton("Удалить")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.clicked.connect(self.delete_selected)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        close_button = QPushButton("Готово")
        close_button.setObjectName("SoftButton")
        close_button.clicked.connect(self.accept)
        actions.addWidget(close_button)
        self.content_layout.addLayout(actions)

        self.saved_list.currentItemChanged.connect(self._selection_changed)
        self.recent_list.currentItemChanged.connect(self._selection_changed)
        self.pages.currentChanged.connect(self._page_changed)
        self._refresh_lists()
        self.setStyleSheet(DIALOG_STYLE + SESSION_MANAGER_STYLE)

    @staticmethod
    def _create_list():
        widget = QListWidget()
        widget.setObjectName("SessionList")
        widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        return widget

    @staticmethod
    def _session_description(session):
        tabs = session.get("tabs", [])
        count = len(tabs)
        count_text = f"{count} {plural_tabs(count)}"
        stamp = str(session.get("created_at", ""))[:16].replace("T", " ")
        name = str(session.get("name") or "Сессия")
        return f"{name}\n{count_text}" + (f" · {stamp}" if stamp else "")

    def _refresh_lists(self):
        for widget, key in ((self.saved_list, "saved_sessions"), (self.recent_list, "recent_sessions")):
            widget.clear()
            for session in self.data[key]:
                item = QListWidgetItem(self._session_description(session))
                item.setData(Qt.ItemDataRole.UserRole, session)
                item.setToolTip("\n".join(tab.get("url", "") for tab in session.get("tabs", [])))
                widget.addItem(item)
        self._selection_changed()

    def _active_list(self):
        return self.saved_list if self.pages.currentIndex() == 0 else self.recent_list

    def _selected(self):
        item = self._active_list().currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _selection_changed(self, *_args):
        session = self._selected()
        self.open_button.setEnabled(bool(session))
        self.delete_button.setEnabled(bool(session))
        is_saved = self.pages.currentIndex() == 0 and bool(session)
        self.rename_button.setEnabled(is_saved)
        if is_saved:
            self.name_edit.setText(str(session.get("name", "")))
        elif self.pages.currentIndex() == 1:
            self.name_edit.clear()

    def _page_changed(self, _index):
        self._selection_changed()

    def save_current_session(self):
        name = self.name_edit.text().strip()
        tabs = self.current_session.get("tabs", [])
        if not name:
            show_safari_message(self, "Нужно название", "Введите название, под которым сохранить эту сессию.", "warning")
            self.name_edit.setFocus()
            return
        if not tabs:
            show_safari_message(self, "Нет открытых вкладок", "Сейчас нечего сохранять.", "warning")
            return
        now = datetime.now().isoformat(timespec="seconds")
        self.data["saved_sessions"].insert(0, {
            "id": str(uuid.uuid4()),
            "name": name[:100],
            "created_at": now,
            "updated_at": now,
            "tabs": [dict(tab) for tab in tabs],
            "active_index": int(self.current_session.get("active_index", 0) or 0),
        })
        self.pages.setCurrentIndex(0)
        self._refresh_lists()
        self.saved_list.setCurrentRow(0)
        self.name_edit.clear()

    def open_selected(self):
        session = self._selected()
        if not session:
            return
        self.selected_session = dict(session)
        self.accept()

    def rename_selected(self):
        session = self._selected()
        if not session or self.pages.currentIndex() != 0:
            return
        new_name = self.name_edit.text().strip()
        if not new_name:
            show_safari_message(self, "Нужно название", "Название сессии не может быть пустым.", "warning")
            return
        session_id = session.get("id")
        for item in self.data["saved_sessions"]:
            if item.get("id") == session_id:
                item["name"] = new_name[:100]
                item["updated_at"] = datetime.now().isoformat(timespec="seconds")
                break
        self._refresh_lists()
        for index in range(self.saved_list.count()):
            item = self.saved_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole).get("id") == session_id:
                self.saved_list.setCurrentRow(index)
                break

    def delete_selected(self):
        session = self._selected()
        if not session:
            return
        is_saved = self.pages.currentIndex() == 0
        key = "saved_sessions" if is_saved else "recent_sessions"
        label = str(session.get("name") or "эту сессию")
        if not ask_safari_confirmation(self, "Удалить сессию", f"Удалить «{label}»? Это действие нельзя отменить."):
            return
        session_id = session.get("id")
        self.data[key] = [item for item in self.data[key] if item.get("id") != session_id]
        self._refresh_lists()


def plural_tabs(number):
    number = abs(int(number))
    if number % 10 == 1 and number % 100 != 11:
        return "вкладка"
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return "вкладки"
    return "вкладок"


class SessionRecoveryDialog(MacDialog):
    """Ask before restoring tabs left behind by an unexpected shutdown."""

    def __init__(self, tab_count, parent=None):
        super().__init__("Восстановление сессии", parent, allow_maximize=False)
        self.setMinimumWidth(470)
        message = QLabel(
            "Похоже, SafariWindows завершился некорректно.\n\n"
            f"Можно восстановить {tab_count} {plural_tabs(tab_count)} из предыдущего запуска."
        )
        message.setObjectName("MessageText")
        message.setWordWrap(True)
        self.content_layout.addWidget(message)
        self.content_layout.addSpacing(8)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        skip = QPushButton("Начать заново")
        skip.setObjectName("SoftButton")
        skip.clicked.connect(self.reject)
        restore = QPushButton("Восстановить")
        restore.setObjectName("PrimaryButton")
        restore.clicked.connect(self.accept)
        buttons.addWidget(skip)
        buttons.addWidget(restore)
        self.content_layout.addLayout(buttons)
        self.adjustSize()


# ==========================================
# TAB BAR WITH FULL-WIDTH TITLES
# ==========================================

class SafariTabBar(QTabBar):
    """Readable tabs with compact, custom close buttons that stay in bounds."""

    closeRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setExpanding(False)
        self.setElideMode(Qt.TextElideMode.ElideNone)
        self.setUsesScrollButtons(True)
        self.setDrawBase(False)

    def tabSizeHint(self, index):
        text = self.tabText(index)
        natural_width = self.fontMetrics().horizontalAdvance(text) + 78
        width = max(158, min(250, natural_width))
        return QSize(width, 36)

    def install_close_button(self, index):
        """Install a small vector close button inside the tab's right edge."""
        button = QToolButton(self)
        button.setObjectName("TabCloseButton")
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip("Закрыть вкладку")
        button.setIcon(svg_icon("close", "#788294", 48))
        button.setIconSize(QSize(10, 10))
        button.setFixedSize(17, 17)
        button.clicked.connect(
            lambda checked=False, target=button: self._close_button_clicked(target)
        )
        self.setTabButton(index, QTabBar.ButtonPosition.RightSide, button)

    def _close_button_clicked(self, button):
        index = self.tabAt(button.geometry().center())
        if index >= 0:
            self.closeRequested.emit(index)


# ==========================================
# BROWSER TAB
# ==========================================

class BrowserLoadingInfo:
    def __init__(self, error=""):
        self._error = str(error or "")

    def errorString(self):
        return self._error


class BrowserViewAdapter(QObject):
    """QWebView-like adapter over QtWebView2Widget.

    The app's tab/history/navigation code keeps a small QWebView-compatible
    surface, while actual page rendering and downloads are handled by the
    native WebView2 widget.
    """

    titleChanged = Signal(str)
    urlChanged = Signal(QUrl)
    loadProgressChanged = Signal(int)
    loadingChanged = Signal(object)

    def __init__(self, widget, parent=None):
        super().__init__(parent)
        self.widget = widget
        self._url = QUrl("about:blank")
        self._title = ""
        self._loading = False
        self._is_start_page = False
        self._history = []
        self._history_index = -1
        self._history_direction = None

        widget.signals.navigation_requested.connect(
            self._on_navigation_requested
        )
        widget.signals.page_loaded.connect(
            self._on_page_loaded
        )
        widget.signals.title_changed.connect(
            self._on_title_changed
        )

    @staticmethod
    def _event_name(event):
        name = getattr(event, "name", None)
        if callable(name):
            try:
                name = name()
            except Exception:
                name = None
        return str(name or event).lower()

    def _emit_loading(self, loading, error=""):
        self._loading = bool(loading)
        self.loadingChanged.emit(BrowserLoadingInfo(error))
        self.loadProgressChanged.emit(0 if loading else 100)

    def _set_current_url(self, value, emit=True):
        if isinstance(value, QUrl):
            url = QUrl(value)
        else:
            url = QUrl(str(value or ""))

        if not url.isValid() or not url.toString():
            return

        if url.host().lower() != "safari-start.local" and url.scheme().lower() not in ("about", "data"):
            self._is_start_page = False

        changed = url.toString() != self._url.toString()
        self._url = url
        if changed and emit:
            self.urlChanged.emit(QUrl(self._url))

    def _commit_history(self, url):
        key = url.toString() if isinstance(url, QUrl) else str(url or "")
        if not key:
            return

        if self._history_direction:
            # Back/forward already moved the local index. The completed page
            # should confirm that destination, not append a duplicate entry.
            if 0 <= self._history_index < len(self._history):
                expected = self._history[self._history_index]
                if expected == key:
                    self._history_direction = None
                    return
            try:
                found = self._history.index(key)
                self._history_index = found
                self._history_direction = None
                return
            except ValueError:
                self._history_direction = None

        if self._history_index >= 0 and self._history[self._history_index] == key:
            return

        if self._history_index < len(self._history) - 1:
            self._history = self._history[:self._history_index + 1]

        self._history.append(key)
        self._history_index = len(self._history) - 1

    def _on_navigation_requested(self, url):
        self._set_current_url(url)
        self._emit_loading(True)

    def _on_page_loaded(self, event, url):
        event_name = self._event_name(event)
        is_started = "start" in event_name
        is_finished = "finish" in event_name or "complete" in event_name
        is_failed = "fail" in event_name or "error" in event_name

        if is_started:
            self._emit_loading(True)
            return

        if is_finished or is_failed:
            if not self._is_start_page and url:
                self._set_current_url(url)
            elif self._is_start_page:
                self._url = QUrl(START_PAGE_URL)

            self._emit_loading(False, "Загрузка страницы не удалась." if is_failed else "")
            if is_finished:
                self._commit_history(self._url)
                # Install only after the document is ready. The helper does not
                # autofill silently; it displays a user-clickable suggestion.
                QTimer.singleShot(450, self._install_password_helpers)
            return

        # Some backend builds emit only one completion event. Treat an
        # unrecognised page event as a settled navigation rather than leaving
        # the browser permanently marked as loading.
        if not self._is_start_page and url:
            self._set_current_url(url)
        self._emit_loading(False)
        self._commit_history(self._url)

    def _install_password_helpers(self):
        try:
            if self._url.scheme().lower() not in ("http", "https"):
                return
            self.widget.eval_js(PASSWORD_HELPERS_SCRIPT)
        except (AttributeError, RuntimeError, TypeError) as error:
            print("Password helper injection error:", error)

    def _on_title_changed(self, title):
        self._title = str(title or "")
        self.titleChanged.emit(self._title)

    def url(self):
        return QUrl(self._url)

    def title(self):
        return self._title

    def isLoading(self):
        return self._loading

    def setUrl(self, url):
        qurl = QUrl(url) if isinstance(url, QUrl) else QUrl(str(url))
        self._is_start_page = qurl.host().lower() == "safari-start.local"
        self._set_current_url(qurl)
        self._emit_loading(True)
        self.widget.load_url(qurl.toString())

    def loadHtml(self, content, base_url=None):
        if base_url is not None:
            qurl = QUrl(base_url) if isinstance(base_url, QUrl) else QUrl(str(base_url))
        else:
            qurl = QUrl(START_PAGE_URL)
        self._is_start_page = qurl.host().lower() == "safari-start.local"
        self._url = qurl
        self._title = "Начальная страница" if self._is_start_page else self._title
        if self._is_start_page:
            self.titleChanged.emit(self._title)
        self.urlChanged.emit(QUrl(self._url))
        self._emit_loading(True)
        self.widget.load_html(content)

    def reload(self):
        self._emit_loading(True)
        self.widget.reload()

    def canGoBack(self):
        return self._history_index > 0

    def canGoForward(self):
        return 0 <= self._history_index < len(self._history) - 1

    def goBack(self):
        if not self.canGoBack():
            return
        self._history_index -= 1
        self._history_direction = "back"
        self._emit_loading(True)
        self.widget.eval_js("window.history.back();")

    def goForward(self):
        if not self.canGoForward():
            return
        self._history_index += 1
        self._history_direction = "forward"
        self._emit_loading(True)
        self.widget.eval_js("window.history.forward();")


class BrowserTab(QWidget):
    def __init__(self, download_manager, password_manager=None):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        WEBVIEW2_DATA_DIR.mkdir(parents=True, exist_ok=True)

        self.password_bridge = PasswordJsBridge(
            password_manager,
            lambda: self.webview.url().toString() if hasattr(self, "webview") else "",
            lambda: self.webview.title() if hasattr(self, "webview") else "",
            self._fill_current_page,
        ) if password_manager is not None else None

        self.web_widget = QtWebViewWidget(
            parent=self,
            native_child=False,
            lazyload=True,
            user_data_folder=str(WEBVIEW2_DATA_DIR),
            background_color="#FFFFFF",
            clipboard=True,
            context_menus=True,
            autoplay=False,
            hotkeys_zoom=True,
            js_apis=self.password_bridge.bridge if self.password_bridge else None,
            download_started_handler=download_manager.native_download_started,
            download_completed_handler=download_manager.native_download_completed,
            new_window_handler=lambda url: NewWindowResponse.Deny,
        )
        self.webview = BrowserViewAdapter(self.web_widget, self)
        self.layout.addWidget(self.web_widget)

    def _fill_current_page(self, username, password):
        """Fill the visible login form after native user approval."""
        payload = json.dumps(
            {"username": str(username or ""), "password": str(password or "")},
            ensure_ascii=False,
        )
        script = r"""((credentials) => {
            const visible = (el) => !!el && el.getClientRects().length > 0 &&
                getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none';
            const passwordField = Array.from(document.querySelectorAll('input[type="password"]')).find(visible);
            if (!passwordField) return;
            const form = passwordField.form || document;
            const fields = Array.from(form.querySelectorAll('input:not([type="password"])'))
                .filter((el) => visible(el) && !el.disabled && !el.readOnly);
            const score = (el) => {
                const hint = ((el.autocomplete || '') + ' ' + (el.name || '') + ' ' + (el.id || '') + ' ' + (el.type || '')).toLowerCase();
                if (/username|user-name|login|email|e-mail|account/.test(hint)) return 5;
                if (el.type === 'email') return 4;
                if (el.type === 'text') return 2;
                return 0;
            };
            const usernameField = fields.sort((a, b) => score(b) - score(a))[0] || null;
            const setValue = (field, value) => {
                if (!field) return;
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(field, value);
                field.dispatchEvent(new Event('input', { bubbles: true }));
                field.dispatchEvent(new Event('change', { bubbles: true }));
            };
            setValue(usernameField, credentials.username || '');
            setValue(passwordField, credentials.password || '');
        })(__PAYLOAD__);""".replace("__PAYLOAD__", payload)
        try:
            self.web_widget.eval_js(script)
        except (AttributeError, RuntimeError, TypeError) as error:
            print("Password fill injection error:", error)


# ==========================================
# CUSTOM MACOS TITLE BAR
# ==========================================

class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setFixedHeight(32)
        self.setObjectName("TitleBar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(8)

        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)

        self.close_btn = TrafficLightButton("close", self)
        self.minimize_btn = TrafficLightButton("minimize", self)
        self.maximize_btn = TrafficLightButton("maximize", self)

        self.close_btn.setObjectName("closeButton")
        self.minimize_btn.setObjectName("minimizeButton")
        self.maximize_btn.setObjectName("maximizeButton")

        for button in (self.close_btn, self.minimize_btn, self.maximize_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.close_btn.setToolTip("Закрыть Safari")
        self.minimize_btn.setToolTip("Свернуть")
        self.maximize_btn.setToolTip("Развернуть")

        self.close_btn.clicked.connect(window.close)
        self.minimize_btn.clicked.connect(window.showMinimized)
        self.maximize_btn.clicked.connect(window.toggle_maximize)

        buttons_layout.addWidget(self.close_btn)
        buttons_layout.addWidget(self.minimize_btn)
        buttons_layout.addWidget(self.maximize_btn)

        buttons_widget = QWidget()
        buttons_widget.setLayout(buttons_layout)
        buttons_widget.setFixedWidth(55)
        layout.addWidget(buttons_widget)
        layout.addStretch(1)

        title_group = QWidget()
        title_group.setObjectName("WindowTitleGroup")
        title_layout = QHBoxLayout(title_group)
        title_layout.setContentsMargins(4, 1, 4, 1)
        title_layout.setSpacing(6)

        mark = QLabel()
        mark.setPixmap(safari_compass_icon(64).pixmap(19, 19))
        mark.setFixedSize(19, 19)
        title_layout.addWidget(mark)

        self.title = QLabel("Safari")
        self.title.setObjectName("WindowTitle")
        title_layout.addWidget(self.title)

        layout.addWidget(title_group, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)

        spacer = QWidget()
        spacer.setFixedWidth(52)
        spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(spacer)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window.windowHandle()
            if handle:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window.toggle_maximize()
        super().mouseDoubleClickEvent(event)


# ==========================================
# MAIN BROWSER WINDOW
# ==========================================

class SafariWindows(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle(f"SafariWindows {APP_VERSION}")
        self.resize(1450, 900)
        self.setMinimumSize(900, 600)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)

        self._native_snap_enabled = False
        self._user32 = None
        self.shortcuts = []
        self.settings = self.load_settings()
        global ACTIVE_THEME
        ACTIVE_THEME = self.settings.get("theme", "light")
        self.bookmarks = self.load_bookmarks()
        self.history_store = HistoryDatabase(HISTORY_DB_FILE)
        self.download_manager = DownloadManager(self)
        self.password_manager = PasswordManager(self)
        self.update_manager = UpdateManager(self)
        configured_downloads = str(self.settings.get("download_directory", "") or "").strip()
        if configured_downloads:
            try:
                configured_path = Path(configured_downloads).expanduser()
                configured_path.mkdir(parents=True, exist_ok=True)
                if configured_path.is_dir():
                    self.download_manager.download_directory = configured_path
            except OSError as error:
                print("Download directory setting ignored:", error)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        WEBVIEW2_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._browser_loading = {}
        self._history_timers = {}
        self.session_store = SessionStore(SESSION_FILE)
        self.session_data = self.session_store.load()
        self._startup_last_session = {
            "tabs": [dict(item) for item in self.session_data.get("last_session", [])],
            "active_index": int(self.session_data.get("last_active_index", 0) or 0),
        }
        self._startup_session_was_clean = bool(self.session_data.get("last_session_clean", True))
        self._session_restore_in_progress = True
        self._session_ready = False
        self._session_save_timer = QTimer(self)
        self._session_save_timer.setSingleShot(True)
        self._session_save_timer.setInterval(650)
        self._session_save_timer.timeout.connect(self.save_session_snapshot)
        # Mark this process as running before tabs begin loading. If Windows or
        # the process terminates unexpectedly, the next launch can offer recovery.
        self.session_data["last_session_clean"] = False
        self.session_store.save(self.session_data)

        if sys.platform == "win32":
            self._user32 = ctypes.WinDLL("user32", use_last_error=True)

        self.setup_interface()
        self.setup_style()
        self.setup_shortcuts()
        QTimer.singleShot(0, self.restore_startup_session)

        if sys.platform == "win32":
            self.enable_windows_snap()

    # ======================================
    # SETTINGS STORAGE AND WINDOW
    # ======================================

    def load_settings(self):
        settings = dict(DEFAULT_SETTINGS)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not SETTINGS_FILE.exists():
            return settings

        try:
            stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                for key in settings:
                    if key in stored:
                        settings[key] = stored[key]
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print("Settings loading error:", error)

        if settings.get("search_engine") not in SEARCH_ENGINES:
            settings["search_engine"] = DEFAULT_SETTINGS["search_engine"]
        settings["home_page"] = str(settings.get("home_page") or "").strip()
        if settings.get("start_page_background") not in START_PAGE_BACKGROUNDS:
            settings["start_page_background"] = DEFAULT_SETTINGS["start_page_background"]
        settings["start_page_custom_background"] = str(
            settings.get("start_page_custom_background") or ""
        ).strip()
        if (
            settings.get("start_page_background") == "custom"
            and not Path(settings["start_page_custom_background"]).is_file()
        ):
            settings["start_page_background"] = DEFAULT_SETTINGS["start_page_background"]
        settings["download_directory"] = str(settings.get("download_directory") or "").strip()
        settings["save_history"] = bool(settings.get("save_history", True))
        settings["clear_history_on_exit"] = bool(settings.get("clear_history_on_exit", False))
        settings["restore_previous_session"] = bool(settings.get("restore_previous_session", True))
        settings["confirm_close_with_multiple_tabs"] = bool(
            settings.get("confirm_close_with_multiple_tabs", True)
        )
        settings["offer_password_save"] = bool(settings.get("offer_password_save", True))
        settings["offer_password_autofill"] = bool(settings.get("offer_password_autofill", True))
        if settings.get("theme") not in ("light", "dark"):
            settings["theme"] = DEFAULT_SETTINGS["theme"]
        return settings

    def save_settings(self, settings):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            temporary = SETTINGS_FILE.with_suffix(".json.tmp")
            temporary.write_text(
                json.dumps(settings, ensure_ascii=False, indent=4),
                encoding="utf-8",
            )
            temporary.replace(SETTINGS_FILE)
            return True
        except OSError as error:
            show_safari_message(
                self,
                "Не удалось сохранить настройки",
                f"Проверьте доступ к папке данных и повторите попытку.\n\n{error}",
                "error",
            )
            return False

    def show_password_manager(self):
        if not self.password_manager.vault.available:
            show_safari_message(
                self,
                "Хранилище паролей недоступно",
                self.password_manager.vault.error or "Не удалось открыть зашифрованное хранилище.",
                "error",
            )
            return
        dialog = PasswordManagerDialog(self.password_manager, self)
        dialog.exec()

    def show_settings(self):
        dialog = BrowserSettingsDialog(
            self.settings,
            self.download_manager.download_directory,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        updated = dialog.get_settings()
        home_page = updated.get("home_page", "")
        if home_page and not normalize_bookmark_url(home_page):
            show_safari_message(
                self,
                "Некорректный адрес",
                "Укажите корректный адрес сайта, например https://example.com, или оставьте поле пустым.",
                "warning",
            )
            return

        download_path = Path(updated["download_directory"]).expanduser()
        try:
            download_path.mkdir(parents=True, exist_ok=True)
            if not download_path.is_dir():
                raise OSError("Указанный путь не является папкой.")
        except OSError as error:
            show_safari_message(
                self,
                "Папка недоступна",
                f"Не удалось использовать выбранную папку для загрузок.\n\n{error}",
                "error",
            )
            return

        updated["download_directory"] = str(download_path.resolve())
        if not self.save_settings(updated):
            return

        self.settings = updated
        self.download_manager.download_directory = download_path
        self.apply_theme(updated.get("theme", "light"))

    def apply_theme(self, theme):
        global ACTIVE_THEME
        ACTIVE_THEME = "dark" if theme == "dark" else "light"
        self.setup_style()

        icon_color = "#D2D4DC" if ACTIVE_THEME == "dark" else "#55565A"
        for button in self.findChildren(QPushButton):
            icon_name = button.property("safariIconName")
            if icon_name:
                button.setIcon(svg_icon(str(icon_name), icon_color, 64))

        self.refresh_start_pages()

    def restore_startup_session(self):
        """Restore the previous clean session or offer crash recovery."""
        tabs = self._startup_last_session.get("tabs", [])
        should_restore = False

        if tabs and self.settings.get("restore_previous_session", True):
            if self._startup_session_was_clean:
                should_restore = True
            else:
                dialog = SessionRecoveryDialog(len(tabs), self)
                should_restore = dialog.exec() == QDialog.DialogCode.Accepted

        if should_restore:
            self.restore_tabs(self._startup_last_session)
        else:
            self.add_tab()

        self._session_restore_in_progress = False
        self._session_ready = True
        self.save_session_snapshot()

    def capture_current_session(self):
        tabs = []
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            browser = getattr(widget, "webview", None)
            if browser is None:
                continue
            try:
                raw_url = browser.url().toString().strip()
                parsed = QUrl(raw_url)
                if parsed.host().lower() == "safari-start.local" or not raw_url or parsed.scheme().lower() not in ("http", "https"):
                    url = START_PAGE_URL
                else:
                    url = raw_url
                title = (browser.title() or self.tabs.tabText(index) or "").strip()
                tabs.append({"url": url, "title": title[:300]})
            except (RuntimeError, AttributeError):
                continue
        active_index = self.tabs.currentIndex()
        if tabs:
            active_index = max(0, min(active_index, len(tabs) - 1))
        else:
            active_index = 0
        return {"tabs": tabs, "active_index": active_index}

    def schedule_session_save(self, *_args):
        if not getattr(self, "_session_ready", False) or getattr(self, "_session_restore_in_progress", True):
            return
        timer = getattr(self, "_session_save_timer", None)
        if timer is not None:
            timer.start()

    def save_session_snapshot(self):
        if not getattr(self, "_session_ready", False) or getattr(self, "_session_restore_in_progress", True):
            return
        snapshot = self.capture_current_session()
        if snapshot["tabs"]:
            self.session_data["last_session"] = snapshot["tabs"]
            self.session_data["last_active_index"] = snapshot["active_index"]
            self.session_data["last_session_clean"] = False
            self.session_store.save(self.session_data)

    def _add_recent_session(self, snapshot, name=None):
        tabs = snapshot.get("tabs", []) if isinstance(snapshot, dict) else []
        if not tabs:
            return
        now = datetime.now().isoformat(timespec="seconds")
        if not name:
            name = "Сессия от " + datetime.now().strftime("%d.%m.%Y %H:%M")
        entry = {
            "id": str(uuid.uuid4()),
            "name": str(name)[:100],
            "created_at": now,
            "tabs": [dict(item) for item in tabs],
            "active_index": int(snapshot.get("active_index", 0) or 0),
        }
        self.session_data.setdefault("recent_sessions", []).insert(0, entry)
        self.session_data["recent_sessions"] = self.session_data["recent_sessions"][:12]

    def restore_tabs(self, snapshot):
        tabs = SessionStore._valid_tabs(snapshot.get("tabs", []) if isinstance(snapshot, dict) else [])
        if not tabs:
            self.add_tab()
            return

        self._session_restore_in_progress = True
        for index in range(self.tabs.count() - 1, -1, -1):
            widget = self.tabs.widget(index)
            if widget is not None and hasattr(widget, "webview"):
                key = id(widget.webview)
                timer = self._history_timers.pop(key, None)
                if timer is not None:
                    timer.stop()
                    timer.deleteLater()
                self._browser_loading.pop(key, None)
            self.tabs.removeTab(index)
            if widget is not None:
                widget.deleteLater()

        for item in tabs:
            self._create_tab(item.get("url", START_PAGE_URL))
        active_index = int(snapshot.get("active_index", 0) or 0)
        self.tabs.setCurrentIndex(max(0, min(active_index, self.tabs.count() - 1)))
        self._session_restore_in_progress = False
        self._session_ready = True
        self.save_session_snapshot()

    def show_session_manager(self):
        current = self.capture_current_session()
        dialog = SessionManagerDialog(self.session_data, current, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        self.session_data["saved_sessions"] = dialog.data.get("saved_sessions", [])
        self.session_data["recent_sessions"] = dialog.data.get("recent_sessions", [])
        self.session_store.save(self.session_data)
        if dialog.selected_session:
            current_snapshot = self.capture_current_session()
            self._add_recent_session(current_snapshot, "Перед открытием другой сессии")
            self.session_store.save(self.session_data)
            self.restore_tabs(dialog.selected_session)

    def open_session(self, session):
        if not isinstance(session, dict):
            return
        current_snapshot = self.capture_current_session()
        self._add_recent_session(current_snapshot, "Перед открытием другой сессии")
        self.session_store.save(self.session_data)
        self.restore_tabs(session)

    def build_search_url(self, query):
        key = str(self.settings.get("search_engine", "google"))
        template = SEARCH_ENGINES.get(key, SEARCH_ENGINES["google"])[1]
        return template.replace("{query}", quote(str(query), safe=""))

    # ======================================
    # BOOKMARK STORAGE
    # ======================================

    def load_bookmarks(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        if not BOOKMARKS_FILE.exists():
            bookmarks = [dict(item) for item in DEFAULT_BOOKMARKS]
            self.save_bookmarks_data(bookmarks)
            return bookmarks

        try:
            data = json.loads(BOOKMARKS_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise ValueError("Invalid bookmarks format")

            result = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title", "")).strip()
                url = normalize_bookmark_url(str(item.get("url", "")))
                if title and url:
                    result.append({"title": title, "url": url})
            return result

        except (OSError, ValueError, json.JSONDecodeError) as error:
            print("Bookmark loading error:", error)
            return [dict(item) for item in DEFAULT_BOOKMARKS]

    def save_bookmarks_data(self, bookmarks):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            temporary_file = BOOKMARKS_FILE.with_suffix(".json.tmp")
            temporary_file.write_text(
                json.dumps(bookmarks, ensure_ascii=False, indent=4),
                encoding="utf-8",
            )
            temporary_file.replace(BOOKMARKS_FILE)
            return True
        except OSError as error:
            print("Bookmark saving error:", error)
            show_safari_message(
                self,
                "Не удалось сохранить избранное",
                f"Проверьте доступ к папке данных и повторите попытку.\n\n{error}",
                "error",
            )
            return False

    def save_current_bookmarks(self):
        return self.save_bookmarks_data(self.bookmarks)

    # ======================================
    # START PAGE BOOKMARK HTML
    # ======================================

    def build_bookmark_cards(self):
        if not self.bookmarks:
            return """
            <div class="empty-favorites">
                Пока здесь пусто.<br>
                Добавьте любимые сайты через кнопку со звездой в панели браузера.
            </div>
            """

        cards = []
        for bookmark in self.bookmarks:
            title = html.escape(bookmark.get("title", "Без названия"), quote=True)
            url = html.escape(bookmark.get("url", ""), quote=True)
            parsed = urlparse(bookmark["url"])
            domain = parsed.hostname or ""

            favicon_url = (
                "https://www.google.com/s2/favicons?"
                f"domain={quote(domain)}&sz=128"
            )
            favicon_url = html.escape(favicon_url, quote=True)
            first_letter = html.escape((bookmark["title"][:1] or "?").upper(), quote=True)
            domain_text = html.escape(domain)

            cards.append(f"""
            <a class="favorite" href="{url}">
                <div class="fav-icon">
                    <img src="{favicon_url}" alt="" loading="lazy"
                         onerror="this.style.display='none';this.nextElementSibling.style.display='grid'">
                    <span class="fav-fallback">{first_letter}</span>
                </div>
                <div class="fav-info">
                    <div class="fav-name">{title}</div>
                    <div class="fav-url">{domain_text}</div>
                </div>
            </a>
            """)

        return "\n".join(cards)

    @staticmethod
    def _format_recent_visit_time(timestamp):
        try:
            visited = datetime.fromtimestamp(float(timestamp))
        except (TypeError, ValueError, OSError, OverflowError):
            return ""

        today = datetime.now().date()
        if visited.date() == today:
            return "Сегодня, " + visited.strftime("%H:%M")
        if visited.date() == today - timedelta(days=1):
            return "Вчера, " + visited.strftime("%H:%M")
        return visited.strftime("%d.%m.%Y")

    def build_recently_visited_cards(self, limit=8):
        try:
            visits = self.history_store.get_visits(limit=80)
        except (sqlite3.Error, OSError) as error:
            print("Recent sites loading error:", error)
            visits = []

        cards = []
        seen_domains = set()
        for visit in visits:
            raw_url = str(visit.get("url", "") or "")
            parsed = urlparse(raw_url)
            domain = (parsed.hostname or "").lower().removeprefix("www.")
            if parsed.scheme.lower() not in ("http", "https") or not domain:
                continue
            if domain in seen_domains:
                continue
            seen_domains.add(domain)

            title = str(visit.get("title") or domain).strip() or domain
            safe_title = html.escape(title, quote=True)
            safe_url = html.escape(raw_url, quote=True)
            safe_domain = html.escape(domain, quote=True)
            favicon_url = html.escape(
                "https://www.google.com/s2/favicons?" + f"domain={quote(domain)}&sz=128",
                quote=True,
            )
            first_letter = html.escape((title[:1] or "?").upper(), quote=True)
            visit_time = html.escape(
                self._format_recent_visit_time(visit.get("visited_at")),
                quote=True,
            )

            cards.append(f"""
            <a class="recent-site" href="{safe_url}">
                <div class="recent-icon">
                    <img src="{favicon_url}" alt="" loading="lazy"
                         onerror="this.style.display='none';this.nextElementSibling.style.display='grid'">
                    <span class="recent-fallback">{first_letter}</span>
                </div>
                <div class="recent-info">
                    <div class="recent-name">{safe_title}</div>
                    <div class="recent-domain">{safe_domain}</div>
                </div>
                <div class="recent-time">{visit_time}</div>
            </a>
            """)
            if len(cards) >= max(1, int(limit)):
                break

        if not cards:
            return '<div class="empty-recent">Здесь появятся сайты, которые вы недавно посещали.</div>'
        return "\n".join(cards)

    def build_start_page_html(self):
        search_key = str(self.settings.get("search_engine", "google"))
        search_engine = SEARCH_ENGINES.get(search_key, SEARCH_ENGINES["google"])
        search_template = json.dumps(search_engine[1], ensure_ascii=False)
        page = START_PAGE_HTML.replace(
            "<!--BOOKMARKS-->",
            self.build_bookmark_cards(),
        )
        page = page.replace("<!--RECENT_SITES-->", self.build_recently_visited_cards())
        page = page.replace("__SAFARI_SEARCH_URL_TEMPLATE__", search_template)
        background = str(self.settings.get("start_page_background", "aurora"))
        if background not in START_PAGE_BACKGROUNDS:
            background = "aurora"
        custom_background_data = ""
        custom_background_path = Path(
            str(self.settings.get("start_page_custom_background", "") or "")
        )
        if background == "custom":
            try:
                if custom_background_path.is_file():
                    encoded = base64.b64encode(custom_background_path.read_bytes()).decode("ascii")
                    custom_background_data = f"data:image/jpeg;base64,{encoded}"
                else:
                    background = "aurora"
            except OSError as error:
                print("Custom start-page background loading error:", error)
                background = "aurora"
        page = page.replace("__SAFARI_START_BACKGROUND__", background)
        page = page.replace("__SAFARI_CUSTOM_BACKGROUND_DATA__", custom_background_data)
        page = page.replace("__SAFARI_THEME__", ACTIVE_THEME)
        if ACTIVE_THEME == "dark":
            page = page.replace("</style>", DARK_START_PAGE_CSS + "\n</style>", 1)
        page = page.replace("__SAFARI_CUSTOM_BACKGROUND_DATA__", custom_background_data)
        return page

    def refresh_start_pages(self):
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if tab and self.is_start_page(tab.webview):
                self.load_start_page(tab.webview)

    # ======================================
    # BOOKMARK ACTIONS
    # ======================================

    def add_current_bookmark(self):
        browser = self.current_browser()
        if browser is None:
            return

        current_url = browser.url().toString()
        parsed = QUrl(current_url)

        if parsed.scheme().lower() not in ("http", "https"):
            show_safari_message(
                self,
                "Нельзя добавить эту страницу",
                "Откройте обычный сайт перед добавлением в избранное.",
                "warning",
            )
            return

        for bookmark in self.bookmarks:
            if bookmark["url"].rstrip("/") == current_url.rstrip("/"):
                show_safari_message(
                    self,
                    "Сайт уже добавлен",
                    "Этот сайт уже находится в избранном.",
                    "info",
                )
                return

        title = browser.title().strip() or parsed.host()
        dialog = BookmarkEditorDialog(title, current_url, self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        bookmark = dialog.get_bookmark()
        self.bookmarks.append(bookmark)

        if self.save_current_bookmarks():
            self.refresh_start_pages()
        else:
            self.bookmarks.pop()

    def show_bookmark_manager(self):
        current_bookmark = None
        browser = self.current_browser()

        if browser and not self.is_start_page(browser):
            current_url = browser.url().toString()
            parsed = QUrl(current_url)
            if parsed.scheme().lower() in ("http", "https"):
                title = browser.title().strip() or parsed.host()
                current_bookmark = {"title": title, "url": current_url}

        dialog = BookmarkManagerDialog(
            self.bookmarks,
            current_bookmark,
            self,
        )

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        updated_bookmarks = dialog.get_bookmarks()
        previous_bookmarks = self.bookmarks
        self.bookmarks = updated_bookmarks

        if self.save_current_bookmarks():
            self.refresh_start_pages()
        else:
            self.bookmarks = previous_bookmarks

    # ======================================
    # BROWSING HISTORY
    # ======================================

    def show_history(self):
        dialog = HistoryDialog(self.history_store, self)
        dialog.openRequested.connect(self.open_history_url)
        dialog.exec()
        self.refresh_start_pages()

    def show_downloads(self):
        dialog = DownloadsDialog(self.download_manager, self)
        dialog.exec()

    def open_history_url(self, url):
        browser = self.current_browser()
        if browser is None:
            self.add_tab()
            browser = self.current_browser()
        if browser:
            browser.setUrl(QUrl(url))

    def schedule_history_record(self, browser, delay=900):
        if browser is None:
            return

        key = id(browser)
        timer = self._history_timers.get(key)

        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(
                lambda current_browser=browser: self.record_browser_history(current_browser)
            )
            self._history_timers[key] = timer

        timer.start(delay)

    def on_browser_url_changed(self, browser, url):
        self.update_url(browser, url)
        self.schedule_session_save()

        # Some single-page applications change URL without a full page load.
        # The delayed record captures the final URL after rapid redirects settle.
        if not self._browser_loading.get(id(browser), False):
            self.schedule_history_record(browser, 1100)

    def record_browser_history(self, browser):
        if browser is None or not self.settings.get("save_history", True):
            return

        key = id(browser)
        if self._browser_loading.get(key, False):
            return

        try:
            current_url = browser.url().toString()
            parsed = QUrl(current_url)

            if parsed.scheme().lower() not in ("http", "https"):
                return
            if parsed.host().lower() == "safari-start.local":
                return

            title = (browser.title() or "").strip() or parsed.host()
            visit_id = self.history_store.add_visit(current_url, title)
            if visit_id is not None:
                self.refresh_start_pages()

        except (RuntimeError, sqlite3.Error, OSError) as error:
            print("History recording error:", error)

    def update_history_title(self, browser, title):
        if browser is None or self.is_start_page(browser):
            return

        url = browser.url().toString()
        if QUrl(url).scheme().lower() in ("http", "https"):
            try:
                self.history_store.update_latest_title(url, title)
                self.refresh_start_pages()
            except (sqlite3.Error, OSError) as error:
                print("History title update error:", error)

    # ======================================
    # WINDOWS SNAP
    # ======================================

    def enable_windows_snap(self):
        try:
            hwnd = wintypes.HWND(int(self.winId()))

            if hasattr(self._user32, "GetWindowLongPtrW"):
                get_style = self._user32.GetWindowLongPtrW
                set_style = self._user32.SetWindowLongPtrW
            else:
                get_style = self._user32.GetWindowLongW
                set_style = self._user32.SetWindowLongW

            get_style.argtypes = [wintypes.HWND, ctypes.c_int]
            get_style.restype = ctypes.c_ssize_t
            set_style.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_style.restype = ctypes.c_ssize_t

            current_style = int(get_style(hwnd, GWL_STYLE)) & 0xFFFFFFFF
            new_style = (current_style & ~WS_POPUP) | WS_OVERLAPPEDWINDOW
            set_style(hwnd, GWL_STYLE, new_style)
            self._native_snap_enabled = True

            self._user32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND,
                ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int,
                wintypes.UINT,
            ]
            self._user32.SetWindowPos.restype = wintypes.BOOL
            self._user32.GetWindowRect.argtypes = [
                wintypes.HWND, ctypes.POINTER(wintypes.RECT)
            ]
            self._user32.GetWindowRect.restype = wintypes.BOOL

            flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            if not self._user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, flags):
                self._native_snap_enabled = False
                raise ctypes.WinError(ctypes.get_last_error())

        except (AttributeError, OSError, ValueError) as error:
            self._native_snap_enabled = False
            print("Windows Snap initialization error:", error)

    def nativeEvent(self, eventType, message):
        if sys.platform == "win32" and self._native_snap_enabled:
            try:
                msg = wintypes.MSG.from_address(int(message))

                if msg.message == WM_NCCALCSIZE:
                    return True, 0

                if msg.message == WM_NCHITTEST:
                    packed = int(msg.lParam) & 0xFFFFFFFF
                    x = ctypes.c_short(packed & 0xFFFF).value
                    y = ctypes.c_short((packed >> 16) & 0xFFFF).value

                    rect = wintypes.RECT()
                    hwnd = wintypes.HWND(int(self.winId()))

                    if self._user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                        scale = max(1.0, float(self.devicePixelRatioF()))
                        local_x = (x - rect.left) / scale
                        local_y = (y - rect.top) / scale
                        point = QPoint(int(local_x), int(local_y))

                        if not self.isMaximized():
                            border = 7
                            left = local_x < border
                            right = local_x >= self.width() - border
                            top = local_y < border
                            bottom = local_y >= self.height() - border

                            if top and left:
                                return True, HTTOPLEFT
                            if top and right:
                                return True, HTTOPRIGHT
                            if bottom and left:
                                return True, HTBOTTOMLEFT
                            if bottom and right:
                                return True, HTBOTTOMRIGHT
                            if left:
                                return True, HTLEFT
                            if right:
                                return True, HTRIGHT
                            if top:
                                return True, HTTOP
                            if bottom:
                                return True, HTBOTTOM

                        buttons = [
                            self.title_bar.close_btn,
                            self.title_bar.minimize_btn,
                            self.title_bar.maximize_btn,
                        ]

                        for button in buttons:
                            position = button.mapTo(self, QPoint(0, 0))
                            button_rect = QRect(position, button.size())
                            if button_rect.contains(point):
                                return False, 0

                        if 0 <= local_y < self.title_bar.height() and 0 <= local_x < self.width():
                            return True, HTCAPTION

                if msg.message == WM_NCLBUTTONDBLCLK and int(msg.wParam) == HTCAPTION:
                    self.toggle_maximize()
                    return True, 0

            except (TypeError, ValueError, OSError):
                pass

        return super().nativeEvent(eventType, message)

    # ======================================
    # INTERFACE
    # ======================================

    def setup_interface(self):
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.title_bar = TitleBar(self)
        root_layout.addWidget(self.title_bar)

        navigation = QWidget()
        navigation.setObjectName("Navigation")
        navigation.setFixedHeight(46)

        nav_layout = QHBoxLayout(navigation)
        nav_layout.setContentsMargins(16, 5, 16, 5)
        nav_layout.setSpacing(8)

        self.back_btn = self.create_button("back", "Назад")
        self.forward_btn = self.create_button("forward", "Вперёд")
        self.reload_btn = self.create_button("reload", "Обновить")
        self.home_btn = self.create_button("home", "Домашняя страница")
        self.history_btn = self.create_button("history", "История посещений")
        self.downloads_btn = self.create_button("downloads", "Загрузки")
        self.sessions_btn = self.create_button("sessions", "Управление сессиями")
        self.passwords_btn = self.create_button("passwords", "Менеджер паролей")
        self.add_bookmark_btn = self.create_button("bookmark_add", "Добавить сайт в избранное")
        self.manage_bookmarks_btn = self.create_button("bookmark_manage", "Управление избранным")

        self.back_btn.clicked.connect(self.go_back)
        self.forward_btn.clicked.connect(self.go_forward)
        self.reload_btn.clicked.connect(self.reload_page)
        self.home_btn.clicked.connect(self.go_home)
        self.history_btn.clicked.connect(self.show_history)
        self.downloads_btn.clicked.connect(self.show_downloads)
        self.sessions_btn.clicked.connect(self.show_session_manager)
        self.passwords_btn.clicked.connect(self.show_password_manager)
        self.add_bookmark_btn.clicked.connect(self.add_current_bookmark)
        self.manage_bookmarks_btn.clicked.connect(self.show_bookmark_manager)

        navigation_group = QFrame()
        navigation_group.setObjectName("NavigationGroup")
        group_layout = QHBoxLayout(navigation_group)
        group_layout.setContentsMargins(2, 1, 2, 1)
        group_layout.setSpacing(0)
        group_layout.addWidget(self.back_btn)
        group_layout.addWidget(self.forward_btn)
        nav_layout.addWidget(navigation_group)
        nav_layout.addWidget(self.reload_btn)
        nav_layout.addWidget(self.home_btn)

        nav_layout.addStretch(1)

        self.address = QLineEdit()
        self.address.setObjectName("Address")
        self.address.setPlaceholderText("Поиск или адрес сайта")
        self.address.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.address.setFixedHeight(30)
        self.address.setMaximumWidth(690)
        self.address.setMinimumWidth(220)
        self.address.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.address.returnPressed.connect(self.navigate)
        nav_layout.addWidget(self.address, 3)

        nav_layout.addStretch(1)
        nav_layout.addWidget(self.history_btn)
        nav_layout.addWidget(self.downloads_btn)
        nav_layout.addWidget(self.sessions_btn)
        nav_layout.addWidget(self.passwords_btn)
        nav_layout.addWidget(self.add_bookmark_btn)
        nav_layout.addWidget(self.manage_bookmarks_btn)

        self.new_tab_btn = self.create_button("new_tab", "Новая вкладка")
        self.new_tab_btn.clicked.connect(self.add_tab)
        nav_layout.addWidget(self.new_tab_btn)

        self.settings_btn = self.create_button("settings", "Настройки Safari")
        self.settings_btn.clicked.connect(self.show_settings)
        nav_layout.addWidget(self.settings_btn)

        root_layout.addWidget(navigation)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("Tabs")
        self.tabs.setTabBar(SafariTabBar())
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideNone)
        self.tabs.tabBar().setMinimumHeight(36)
        self.tabs.tabBar().closeRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.update_address)
        self.tabs.currentChanged.connect(self.schedule_session_save)
        self.tabs.tabBar().tabMoved.connect(lambda *_: self.schedule_session_save())

        root_layout.addWidget(self.tabs)
        self.setCentralWidget(root)

    # ======================================
    # SHORTCUTS
    # ======================================

    def setup_shortcuts(self):
        shortcuts = {
            "Ctrl+T": self.add_tab,
            "Ctrl+W": self.close_current_tab,
            "Ctrl+L": self.focus_address,
            "Ctrl+R": self.reload_page,
            "Ctrl+Home": self.go_home,
            "Ctrl+D": self.add_current_bookmark,
            "Ctrl+Shift+B": self.show_bookmark_manager,
            "Ctrl+H": self.show_history,
            "Ctrl+J": self.show_downloads,
            "Ctrl+Shift+S": self.show_session_manager,
            "Ctrl+Shift+P": self.show_password_manager,
            "Ctrl+,": self.show_settings,
            "F5": self.reload_page,
        }

        for key, callback in shortcuts.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)

    def focus_address(self):
        self.address.setFocus()
        self.address.selectAll()

    # ======================================
    # BUTTONS AND STYLES
    # ======================================

    def create_button(self, icon_name, tooltip):
        button = QPushButton()
        button.setObjectName("NavigationButton")
        button.setFixedSize(29, 29)
        icon_color = "#D2D4DC" if ACTIVE_THEME == "dark" else "#55565A"
        button.setIcon(svg_icon(icon_name, icon_color, 64))
        button.setProperty("safariIconName", icon_name)
        button.setIconSize(QSize(18, 18))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        return button

    def setup_style(self):
        if ACTIVE_THEME == "dark":
            self.setStyleSheet("""
                QMainWindow { background: #1B1C20; }
                #TitleBar { background: #222329; border-bottom: 1px solid #393B43; }
                #WindowTitleGroup { background: transparent; border: none; }
                #WindowTitle { color: #DADCE2; font-size: 11px; font-weight: 600; }
                #Navigation { background: #1D1E22; border-bottom: 1px solid #393B43; }
                #NavigationGroup { background: #2A2B31; border: 1px solid #42444D; border-radius: 9px; }
                QPushButton#NavigationButton { background: transparent; border: none; border-radius: 8px; padding: 0; }
                QPushButton#NavigationButton:hover { background: #373840; }
                QPushButton#NavigationButton:pressed { background: #42444D; }
                QPushButton#NavigationButton:disabled { background: transparent; }
                QLineEdit#Address { background: #292A30; border: 1px solid #45474F; border-radius: 9px; padding: 0 15px; color: #F1F2F5; font-size: 12px; selection-background-color: #345B8E; }
                QLineEdit#Address:focus { background: #2C2D33; border: 1px solid #2684FF; }
                QLineEdit#Address::placeholder { color: #92949C; }
                QTabWidget#Tabs::pane { border: none; background: #1B1C20; }
                QTabWidget#Tabs::tab-bar { alignment: left; }
                QTabBar { background: #24252A; qproperty-drawBase: 0; }
                QTabBar::tab { background: #303137; color: #B7B9C2; min-width: 158px; max-width: 250px; height: 30px; padding: 0 28px 0 14px; margin: 3px 2px 2px 2px; border: 1px solid transparent; border-radius: 8px; font-size: 11px; font-weight: 500; }
                QTabBar::tab:selected { background: #1B1C20; color: #F1F2F5; border-color: #45474F; }
                QTabBar::tab:hover:!selected { background: #3A3B42; color: #F1F2F5; }
                QTabBar QToolButton#TabCloseButton { min-width: 17px; max-width: 17px; min-height: 17px; max-height: 17px; padding: 0; margin: 0 5px 0 0; border: none; border-radius: 8px; background: transparent; }
                QTabBar QToolButton#TabCloseButton:hover { background: #484A53; }
                QTabBar QToolButton#TabCloseButton:pressed { background: #555761; }
                QTabBar QToolButton { background: #303137; border: none; border-radius: 7px; min-width: 18px; min-height: 18px; }
                QTabBar QToolButton:hover { background: #45474F; }
            """)
            return

        self.setStyleSheet("""
            QMainWindow { background: #F5F5F7; }
            #TitleBar {
                background: #F2F2F5;
                border-bottom: 1px solid #DADAE0;
            }
            #WindowTitleGroup {
                background: transparent;
                border: none;
            }
            #WindowTitle { color: #3A3A3C; font-size: 11px; font-weight: 600; }

            #Navigation {
                background: #F5F5F7;
                border-bottom: 1px solid #D8D8DE;
            }
            #NavigationGroup {
                background: #E9E9ED;
                border: 1px solid #D8D8DE;
                border-radius: 9px;
            }
            QPushButton#NavigationButton {
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 0;
            }
            QPushButton#NavigationButton:hover { background: #E6E6EA; }
            QPushButton#NavigationButton:pressed { background: #DCDCE1; }
            QPushButton#NavigationButton:disabled { background: transparent; }

            QLineEdit#Address {
                background: #FFFFFF;
                border: 1px solid #D1D1D6;
                border-radius: 9px;
                padding: 0 15px;
                color: #1D1D1F;
                font-size: 12px;
                selection-background-color: #B8D5FF;
            }
            QLineEdit#Address:focus {
                background: #FFFFFF;
                border: 1px solid #007AFF;
            }
            QLineEdit#Address::placeholder { color: #98989D; }

            QTabWidget#Tabs::pane {
                border: none;
                background: #FFFFFF;
            }
            QTabWidget#Tabs::tab-bar { alignment: left; }
            QTabBar {
                background: #E9E9ED;
                qproperty-drawBase: 0;
            }
            QTabBar::tab {
                background: #E3E3E7;
                color: #6E6E73;
                min-width: 158px;
                max-width: 250px;
                height: 30px;
                padding: 0 28px 0 14px;
                margin: 3px 2px 2px 2px;
                border: 1px solid transparent;
                border-radius: 8px;
                font-size: 11px;
                font-weight: 500;
            }
            QTabBar::tab:selected {
                background: #FFFFFF;
                color: #1D1D1F;
                border-color: #D4D4DA;
            }
            QTabBar::tab:hover:!selected {
                background: #DADAE0;
                color: #3A3A3C;
            }
            QTabBar QToolButton#TabCloseButton {
                min-width: 17px;
                max-width: 17px;
                min-height: 17px;
                max-height: 17px;
                padding: 0;
                margin: 0 5px 0 0;
                border: none;
                border-radius: 8px;
                background: transparent;
            }
            QTabBar QToolButton#TabCloseButton:hover { background: #E5E5EA; }
            QTabBar QToolButton#TabCloseButton:pressed { background: #D8D8DE; }
            QTabBar QToolButton {
                background: #E3E3E7;
                border: none;
                border-radius: 7px;
                min-width: 18px;
                min-height: 18px;
            }
            QTabBar QToolButton:hover { background: #D7D7DD; }
        """)

    # ======================================
    # WINDOW CONTROLS
    # ======================================

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ======================================
    # START PAGE
    # ======================================

    def is_start_page(self, browser):
        return bool(browser and browser.url().host().lower() == "safari-start.local")

    def load_start_page(self, browser):
        if browser is None:
            return

        browser.loadHtml(
            self.build_start_page_html(),
            QUrl(START_PAGE_URL),
        )

        if browser == self.current_browser():
            self.address.clear()

    def go_home(self):
        browser = self.current_browser()
        if browser is None:
            return

        configured_home = str(self.settings.get("home_page", "") or "").strip()
        if configured_home:
            normalized = normalize_bookmark_url(configured_home)
            if normalized:
                browser.setUrl(QUrl(normalized))
                return

        self.load_start_page(browser)

    # ======================================
    # BROWSER ENGINE AND TABS
    # ======================================

    def current_browser(self):
        tab = self.tabs.currentWidget()
        return tab.webview if tab else None

    def add_tab(self):
        self._create_tab(None)

    def _create_tab(self, url=None):
        tab = BrowserTab(self.download_manager, self.password_manager)
        index = self.tabs.addTab(tab, "Начальная страница")
        self.tabs.tabBar().install_close_button(index)
        self.tabs.setCurrentIndex(index)

        browser = tab.webview
        browser.titleChanged.connect(lambda title, b=browser: self.update_title(b, title))
        browser.urlChanged.connect(lambda changed_url, b=browser: self.on_browser_url_changed(b, changed_url))
        browser.loadProgressChanged.connect(lambda progress, b=browser: self.update_navigation(b))
        browser.loadingChanged.connect(lambda info, b=browser: self.on_loading_changed(b, info))

        target = str(url or "").strip()
        parsed = QUrl(target) if target else QUrl()
        if parsed.host().lower() == "safari-start.local" or not target:
            self.load_start_page(browser)
        elif parsed.scheme().lower() in ("http", "https"):
            browser.setUrl(parsed)
        else:
            self.load_start_page(browser)
        self.update_navigation(browser)
        self.schedule_session_save()
        return tab

    def on_loading_changed(self, browser, info):
        try:
            error = info.errorString()
            if error:
                print("WebView2 loading error:", error)
        except (AttributeError, RuntimeError):
            pass

        try:
            is_loading = bool(browser.isLoading())
            self._browser_loading[id(browser)] = is_loading

            timer = self._history_timers.get(id(browser))
            if is_loading:
                if timer is not None:
                    timer.stop()
            else:
                # Wait briefly so the final redirect URL and document title settle.
                self.schedule_history_record(browser, 350)
            self.schedule_session_save()
        except (AttributeError, RuntimeError):
            pass

        self.update_navigation(browser)

    def close_tab(self, index):
        if self.tabs.count() > 1:
            widget = self.tabs.widget(index)
            if widget is not None and hasattr(widget, "webview"):
                key = id(widget.webview)
                timer = self._history_timers.pop(key, None)
                if timer is not None:
                    timer.stop()
                    timer.deleteLater()
                self._browser_loading.pop(key, None)
            self.tabs.removeTab(index)
            widget.deleteLater()
            self.schedule_session_save()
        else:
            self.close()

    def close_current_tab(self):
        index = self.tabs.currentIndex()
        if index >= 0:
            self.close_tab(index)

    # ======================================
    # ADDRESS BAR AND NAVIGATION
    # ======================================

    def navigate(self):
        text = self.address.text().strip()
        if not text:
            return

        lower_text = text.lower()

        if lower_text.startswith(("http://", "https://")):
            url = text
        elif lower_text.startswith(("localhost", "127.0.0.1")):
            url = "http://" + text
        elif " " not in text and "." in text:
            url = "https://" + text
        else:
            url = self.build_search_url(text)

        browser = self.current_browser()
        if browser:
            browser.setUrl(QUrl(url))

    def go_back(self):
        browser = self.current_browser()
        if browser and browser.canGoBack():
            browser.goBack()

    def go_forward(self):
        browser = self.current_browser()
        if browser and browser.canGoForward():
            browser.goForward()

    def reload_page(self):
        browser = self.current_browser()
        if browser:
            if self.is_start_page(browser):
                self.load_start_page(browser)
            else:
                browser.reload()

    def update_navigation(self, browser=None):
        current = self.current_browser()
        if current is None:
            return
        self.back_btn.setEnabled(current.canGoBack())
        self.forward_btn.setEnabled(current.canGoForward())

    def update_address(self, index):
        if index >= 0:
            browser = self.current_browser()
            if browser:
                if self.is_start_page(browser):
                    self.address.clear()
                else:
                    self.address.setText(browser.url().toString())
                self.update_navigation(browser)

    def update_url(self, browser, url):
        if browser == self.current_browser():
            if self.is_start_page(browser):
                self.address.clear()
            else:
                self.address.setText(url.toString())
        self.update_navigation(browser)

    def update_title(self, browser, title):
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if tab and tab.webview == browser:
                if self.is_start_page(browser):
                    tab_title = "Начальная страница"
                    tooltip = "Начальная страница — Safari"
                else:
                    full_title = (title or "").strip()
                    host = browser.url().host().removeprefix("www.")
                    if len(full_title) <= 2 and host:
                        full_title = host
                    if not full_title:
                        full_title = host or "Новая вкладка"
                    tab_title = full_title if len(full_title) <= 28 else full_title[:27] + "…"
                    tooltip = f"{full_title}\n{browser.url().toString()}"
                self.tabs.setTabText(index, tab_title)
                self.tabs.setTabToolTip(index, tooltip)
                self.update_history_title(browser, title)
                self.schedule_session_save()
                break


    def closeEvent(self, event):
        tab_count = self.tabs.count() if hasattr(self, "tabs") else 0
        if (
            not getattr(self, "_skip_close_confirmation", False)
            and self.settings.get("confirm_close_with_multiple_tabs", True)
            and tab_count > 1
        ):
            confirmed = ask_safari_confirmation(
                self,
                "Закрыть SafariWindows?",
                f"Открыто вкладок: {tab_count}.\nВы действительно хотите закрыть браузер?",
                accept_text="Закрыть браузер",
            )
            if not confirmed:
                event.ignore()
                return

        try:
            if hasattr(self, "_session_save_timer"):
                self._session_save_timer.stop()
            snapshot = self.capture_current_session()
            if snapshot.get("tabs"):
                self._add_recent_session(snapshot)
                self.session_data["last_session"] = snapshot["tabs"]
                self.session_data["last_active_index"] = snapshot["active_index"]
            # Set the clean marker only after the final state and recent-session
            # entry have been written successfully.
            self.session_data["last_session_clean"] = True
            if not self.session_store.save(self.session_data):
                self.session_data["last_session_clean"] = False
        except (AttributeError, RuntimeError, OSError, TypeError, ValueError) as error:
            print("Session shutdown save error:", error)
        
        try:
            self.download_manager.shutdown()
        except (AttributeError, RuntimeError):
            pass

        if self.settings.get("clear_history_on_exit", False):
            try:
                self.history_store.clear()
            except (AttributeError, sqlite3.Error, OSError) as error:
                print("History cleanup error:", error)

        super().closeEvent(event)


# ==========================================
# APPLICATION ENTRY POINT
# ==========================================

if __name__ == "__main__":
    if sys.platform != "win32":
        raise RuntimeError("This WebView2 configuration requires Windows.")

    app = QApplication(sys.argv)
    app.setApplicationName("SafariWindows")

    window = SafariWindows()
    window.show()

    sys.exit(app.exec())
