"""
main.py
Entry point for the Class XI Computer Science Teacher Organiser (Localhost Web App).
Run with: python3 main.py  (or python main.py)
Automatically uses the local .venv if present and prints a clickable localhost URL.
"""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path


def _ensure_venv_if_needed() -> None:
    """
    If a user runs `python3 main.py` without activating `.venv`, automatically
    re-launch inside `.venv` when any required library (pymupdf, python-docx,
    reportlab, beautifulsoup4, requests) lives there.
    """
    try:
        import bs4  # noqa: F401
        import docx  # noqa: F401
        import pymupdf  # noqa: F401
        import reportlab  # noqa: F401
        import requests  # noqa: F401
        return
    except ImportError:
        pass

    root = Path(__file__).resolve().parent
    candidates = [
        root / ".venv" / "bin" / "python",
        root / ".venv" / "Scripts" / "python.exe",
    ]
    for venv_py in candidates:
        venv_root = venv_py.parent.parent.resolve()
        if venv_py.is_file() and Path(sys.prefix).resolve() != venv_root:
            os.execv(str(venv_py), [str(venv_py), str(Path(__file__).resolve()), *sys.argv[1:]])


def main() -> int:
    _ensure_venv_if_needed()

    from app_config import AppPaths, load_settings
    from database import Database
    from web_server import create_server

    paths = AppPaths()
    db = Database(paths.db_path)
    settings = load_settings(paths, db)

    preferred_port = int(os.environ.get("PORT", settings.get("server_port", 8000)))
    server, port, ctx = create_server(paths, db, port=preferred_port)
    url = f"http://localhost:{port}"

    ctx.scheduler.start()

    print("=" * 64)
    print("  Class XI CS Organiser (New Sindh Curriculum 2026)")
    print(f"  Localhost Link : {url}")
    print(f"  Direct IP Link : http://127.0.0.1:{port}")
    print("  Daily Scraper  : Active (auto-checks BIEK on startup & every 24h)")
    print("  Press Ctrl+C to stop the server.")
    print("=" * 64)
    sys.stdout.flush()

    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        ctx.scheduler.stop()
        server.shutdown()
        server.server_close()
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
