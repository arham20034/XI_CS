"""
app_config.py
Manages application folders, user settings (settings.json), and editable scraper sources (sources.json).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict


def _load_local_env_file() -> None:
    """Load optional project-root .env values without overriding shell/host settings."""
    env_file = Path(__file__).resolve().parent / ".env"
    if not env_file.is_file():
        return
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value.startswith(("'", '"')) and value.endswith(value[0]) and len(value) >= 2:
            value = value[1:-1]
        if key and key.replace("_", "").isalnum():
            os.environ.setdefault(key, value)


_load_local_env_file()


def ensure_venv_site_packages() -> None:
    """Append local .venv site-packages to sys.path when invoked outside .venv."""
    app_dir = Path(__file__).resolve().parent
    for pattern in (
        app_dir / ".venv" / "lib" / "python*" / "site-packages",
        app_dir / ".venv" / "Lib" / "site-packages",
    ):
        for sp in sorted(app_dir.glob(str(pattern.relative_to(app_dir)))):
            sp_str = str(sp)
            if sp.is_dir() and sp_str not in sys.path:
                sys.path.append(sp_str)


ensure_venv_site_packages()

DEFAULT_SETTINGS: Dict[str, Any] = {
    "theme_mode": "auto",               # "auto", "light", or "dark"
    "accent_color": "ocean blue",       # "yellow", "ocean blue", "violet", "emerald", "rose"
    "auto_check_on_startup": True,      # Check BIEK automatically on startup
    "daily_scrape_enabled": True,       # Run daily background scrape automatically every 24h
    "daily_scrape_interval_hours": 24,  # Interval in hours between automatic scrapes
    "show_old_book_items": False,       # Hide OLD BOOK items by default
    "book_pdf_path": "",                # Path to the loaded Class XI New Book PDF
    "tesseract_cmd": "",                # Optional custom path to tesseract executable
    "server_port": 8000,                # Preferred localhost HTTP port
}

DEFAULT_SOURCES: Dict[str, Any] = {
    "_instructions": (
        "Edit this file to add more websites later. Set 'enabled' to true to check a website, "
        "or false to turn it off. Keep 'request_delay_seconds' at least 1.5 to be polite."
    ),
    "request_delay_seconds": 2.0,
    "timeout_seconds": 20,
    "user_agent": "XI-CS-TeacherOrganiser/1.0 (Educational Classroom Tool for Class XI Computer Science)",
    "sources": [
        {
            "id": "biek_official",
            "name": "Board of Intermediate Education Karachi (BIEK)",
            "base_url": "https://www.biek.edu.pk",
            "enabled": True,
            "pages": [
                {"url": "https://www.biek.edu.pk/default.asp", "category": "Model Papers & Home"},
                {"url": "https://www.biek.edu.pk/Datesheet.asp", "category": "Date Sheet"},
                {"url": "https://www.biek.edu.pk/notifications.asp", "category": "Notices & Circulars"},
                {"url": "https://www.biek.edu.pk/press_release.asp", "category": "Press Release"},
                {"url": "https://www.biek.edu.pk/mcq.asp", "category": "MCQs"},
                {"url": "https://www.biek.edu.pk/PapersScheme-2023.asp", "category": "Syllabus & Scheme"},
            ],
        },
        {
            "id": "custom_example_disabled",
            "name": "Example Extra Source (Disabled by default)",
            "base_url": "https://ebooks.stbb.edu.pk",
            "enabled": False,
            "pages": [
                {"url": "https://ebooks.stbb.edu.pk/", "category": "Syllabus & Books"}
            ],
        },
    ],
}


def get_app_dir() -> Path:
    """Return the project data folder."""
    return Path(__file__).resolve().parent


class AppPaths:
    """Holds all important folder and file paths for the application."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.app_dir: Path = (base_dir or get_app_dir()).resolve()
        self.static_dir: Path = self.app_dir / "static"
        self.serverless = bool(os.environ.get("VERCEL"))
        self.cloud_only = bool(
            self.serverless or os.environ.get("SUPABASE_DATABASE_URL") or os.environ.get("DATABASE_URL")
        )
        self.runtime_dir = Path(tempfile.gettempdir()) / "xi-cs-organiser" if self.cloud_only else self.app_dir
        self.db_path: Path = self.runtime_dir / "xi_cs_organiser.db"
        self.settings_path: Path = self.app_dir / "settings.json"
        self.sources_path: Path = self.app_dir / "sources.json"
        self.downloads_dir: Path = self.runtime_dir / "downloads"
        self.exports_dir: Path = self.runtime_dir / "exports"
        self.cache_dir: Path = self.runtime_dir / "cache"
        self.ensure_layout()

    def ensure_layout(self) -> None:
        # Cloud / Supabase deployments must not store persistent data locally.
        if self.cloud_only:
            return
        self.downloads_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if not self.sources_path.exists():
            self.sources_path.write_text(
                json.dumps(DEFAULT_SOURCES, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )


def load_settings(paths: AppPaths, db: Any = None) -> Dict[str, Any]:
    """Load settings from Supabase/DB app_state (or settings.json when local)."""
    settings = dict(DEFAULT_SETTINGS)
    if not getattr(paths, "cloud_only", paths.serverless) and paths.settings_path.exists():
        try:
            raw = json.loads(paths.settings_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                settings.update(raw)
        except (OSError, json.JSONDecodeError):
            pass
    if db is not None:
        try:
            stored = json.loads(db.get_state("runtime_settings", "") or "{}")
            if isinstance(stored, dict):
                settings.update(stored)
        except (TypeError, json.JSONDecodeError):
            pass
    return settings


def save_settings(paths: AppPaths, settings: Dict[str, Any], db: Any = None) -> None:
    """Persist settings dictionary to Supabase/DB app_state (and local file only in offline mode)."""
    merged = dict(DEFAULT_SETTINGS)
    merged.update(settings)
    if db is not None:
        db.set_state("runtime_settings", json.dumps(merged, ensure_ascii=False))
    if not getattr(paths, "cloud_only", paths.serverless):
        paths.settings_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")


def load_sources(paths: AppPaths, db: Any = None) -> Dict[str, Any]:
    """Load editable sources from Supabase/DB app_state (or sources.json when local)."""
    if db is not None:
        try:
            stored = json.loads(db.get_state("runtime_sources", "") or "{}")
            if isinstance(stored, dict) and "sources" in stored:
                return stored
        except (TypeError, json.JSONDecodeError):
            pass
    if not getattr(paths, "cloud_only", paths.serverless) and paths.sources_path.exists():
        try:
            raw = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and "sources" in raw:
                return raw
        except (OSError, json.JSONDecodeError):
            pass
    return dict(DEFAULT_SOURCES)


def save_sources(paths: AppPaths, sources_data: Dict[str, Any], db: Any = None) -> None:
    """Save modified sources to Supabase/DB app_state (and local file only in offline mode)."""
    if db is not None:
        db.set_state("runtime_sources", json.dumps(sources_data, ensure_ascii=False))
    if not getattr(paths, "cloud_only", paths.serverless):
        paths.sources_path.write_text(json.dumps(sources_data, indent=2, ensure_ascii=False), encoding="utf-8")
