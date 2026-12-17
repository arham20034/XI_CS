"""Vercel HTTP function adapter for the existing application routes."""

from __future__ import annotations

import sys
import os
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app_config import AppPaths, load_settings
from database import Database
from web_server import create_app_context, make_handler

paths = AppPaths(ROOT)
db = Database(paths.db_path)
context = create_app_context(paths, db, initialize_local_data=False)
LocalHandler = make_handler(context)


class handler(LocalHandler):
    """Route Vercel's rewritten /api/index request back to the app API path."""

    def _restore_original_path(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        raw_path = params.pop("__path", [None])[0]
        if raw_path is not None:
            original_path = "/" + str(raw_path).lstrip("/")
        else:
            original_path = parsed.path or "/"
        query = urllib.parse.urlencode(params, doseq=True)
        self.path = original_path + (f"?{query}" if query else "")

    def do_GET(self) -> None:
        self._restore_original_path()
        if urllib.parse.urlsplit(self.path).path == "/api/cron":
            secret = os.environ.get("CRON_SECRET", "")
            supplied = self.headers.get("Authorization", "")
            if not secret or supplied != f"Bearer {secret}":
                return self._send_json({"ok": False, "error": "Unauthorized"}, 401)
            if not load_settings(paths, db).get("daily_scrape_enabled", True):
                return self._send_json({"ok": True, "message": "Daily scraping is disabled."})
            result = context.scheduler.run_now(trigger_type="daily_auto")
            return self._send_json(result, 200 if result.get("ok") else 503)
        super().do_GET()

    def do_POST(self) -> None:
        self._restore_original_path()
        super().do_POST()
