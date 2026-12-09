"""
web_server.py
Localhost HTTP web server (using Python's built-in ThreadingHTTPServer) serving
the White & Light Blue web UI and JSON API for the Class XI CS Organiser.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import secrets
import socket
import tempfile
import threading
import time
import urllib.parse
from datetime import datetime
from http import HTTPStatus, cookies as http_cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from app_config import AppPaths, load_settings, load_sources, save_settings, save_sources
from auth_manager import (
    STUDENT_PERMISSION_SCHEMA,
    build_otpauth_uri,
    generate_totp_secret,
    render_qr_svg,
    verify_password,
    verify_totp_code,
)
from book_parser import extract_chapter_content, parse_toc_from_pdf, parse_toc_from_text
from classifier import build_chapter_profiles, match_text_to_chapter
from database import Database
from diagram_renderer import render_diagram_png, render_diagram_svg
from exporter import (
    build_test_paper,
    export_question_bank_to_docx,
    export_question_bank_to_pdf,
    export_test_to_docx,
    export_test_to_pdf,
    render_test_preview_html,
)
from pdf_extractor import is_ocr_available
from practice_bank import (
    import_local_model_paper_if_present,
    import_pdf_into_practice_and_chapters,
    populate_practice_questions_for_chapters,
)
from scraper import DailyScraperScheduler, PoliteScraper


class BookImportState:
    """Tracks background PDF import progress for the web UI."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.running = False
        self.percent = 0
        self.message = "Idle"
        self.last_error = ""

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "running": self.running,
                "percent": self.percent,
                "message": self.message,
                "last_error": self.last_error,
            }


class AppContext:
    """Shared application state passed to HTTP request handlers."""

    def __init__(self, paths: AppPaths, db: Database, scheduler: DailyScraperScheduler) -> None:
        self.paths = paths
        self.db = db
        self.scheduler = scheduler
        self.book_state = BookImportState()
        self.last_generated_paper: Optional[Dict[str, Any]] = None
        self.last_test_sig: Optional[str] = None
        self._auth_lock = threading.Lock()
        self.mfa_challenges: Dict[str, Dict[str, Any]] = {}

    def initialize_local_data(self) -> None:
        """
        On startup:
        - Clean any old-book or 2026 items from BIEK feed.
        - Load textbook TOC automatically if chapters are missing or incomplete.
        - Populate genuine book Exercise questions + solutions, BIEK 2027 Model Paper
          questions, and Topic Practice questions (Theory & Coding).
        """
        settings = load_settings(self.paths)
        tess = str(settings.get("tesseract_cmd", ""))

        self.db.reclassify_and_clean_biek_items()

        existing_chapters = self.db.get_chapters()
        if len(existing_chapters) <= 1:
            candidate_pdf = str(settings.get("book_pdf_path", ""))
            pdfs = (
                [Path(candidate_pdf)]
                if candidate_pdf and Path(candidate_pdf).is_file()
                else [
                    p
                    for p in sorted(self.paths.app_dir.glob("*.pdf"))
                    if "model" not in p.stem.lower()
                ]
            )
            if pdfs:
                try:
                    chapters, _ = parse_toc_from_pdf(pdfs[0], custom_tesseract_path=tess)
                    if len(chapters) > len(existing_chapters):
                        self.db.replace_chapters_from_book(chapters)
                        settings["book_pdf_path"] = str(pdfs[0])
                        save_settings(self.paths, settings)
                except Exception:
                    pass

        populate_practice_questions_for_chapters(self.db)
        import_local_model_paper_if_present(self.db, self.paths.app_dir, tesseract_cmd=tess)
        populate_practice_questions_for_chapters(self.db)

    def start_book_import_thread(
        self, pdf_path: str, extract_full: bool, single_chapter_id: Optional[int] = None
    ) -> bool:
        with self.book_state.lock:
            if self.book_state.running:
                return False
            self.book_state.running = True
            self.book_state.percent = 0
            self.book_state.message = "Starting PDF scan..."
            self.book_state.last_error = ""

        def worker() -> None:
            settings = load_settings(self.paths)
            tess = str(settings.get("tesseract_cmd", ""))
            try:
                if single_chapter_id is not None:
                    ch = self.db.get_chapter(single_chapter_id)
                    if ch:
                        self._extract_one_chapter(pdf_path, ch, 1, 1, tess)
                else:
                    chapters, _ = parse_toc_from_pdf(pdf_path, custom_tesseract_path=tess)
                    if not chapters:
                        raise RuntimeError(
                            "Could not detect chapters in that PDF. Try pasting the Table of Contents instead."
                        )
                    self.db.replace_chapters_from_book(chapters)
                    saved = self.db.get_chapters()
                    if extract_full:
                        for idx, ch in enumerate(saved, start=1):
                            self._extract_one_chapter(pdf_path, ch, idx, len(saved), tess)
                        profiles = build_chapter_profiles(self.db.get_chapters())
                        for q in self.db.get_questions(unsorted_only=True):
                            blob = q["question_text"] + " " + " ".join(q.get("options", []))
                            ch_id, _ = match_text_to_chapter(blob, profiles, min_score=1.5)
                            if ch_id is not None:
                                self.db.assign_question_chapter(q["id"], ch_id)

                    populate_practice_questions_for_chapters(self.db)
                    import_local_model_paper_if_present(self.db, self.paths.app_dir, tesseract_cmd=tess)
                    populate_practice_questions_for_chapters(self.db)

                with self.book_state.lock:
                    self.book_state.percent = 100
                    self.book_state.message = "Book chapters, exercises & practice topics ready."
            except Exception as exc:
                with self.book_state.lock:
                    self.book_state.last_error = str(exc)
                    self.book_state.message = f"Import error: {exc}"
            finally:
                with self.book_state.lock:
                    self.book_state.running = False

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _extract_one_chapter(
        self, pdf_path: str, ch: Dict[str, Any], idx: int, total_chs: int, tess: str
    ) -> None:
        def cb(p_idx: int, p_tot: int, txt: str) -> None:
            pct = int(((idx - 1) + (p_idx / max(1, p_tot))) / max(1, total_chs) * 100)
            with self.book_state.lock:
                self.book_state.percent = pct
                self.book_state.message = f"Ch {ch['chapter_number']}/{total_chs}: {txt}"

        data = extract_chapter_content(
            pdf_path=pdf_path,
            chapter=ch,
            use_ocr=True,
            custom_tesseract_path=tess,
            progress_cb=cb,
        )
        self.db.update_chapter_extracted_data(
            chapter_id=ch["id"],
            summary=data["summary"],
            key_points=data["key_points"],
            slos=data["slos"],
            subtopics=data["subtopics"] or ch.get("subtopics", []),
            keywords=data["keywords"] or ch.get("keywords", []),
            raw_text=data["raw_text"],
            ocr_completed=data["ocr_completed"],
        )
        for ex in data["exercises"]:
            ex["chapter_id"] = ch["id"]
            self.db.add_question_if_unique(ex)


def make_handler(ctx: AppContext):
    """Create a RequestHandler class bound to `ctx`."""

    class AppHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, data: Any, status: int = HTTPStatus.OK, set_cookie: str = "") -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if set_cookie:
                self.send_header("Set-Cookie", set_cookie)
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(
            self,
            content: bytes,
            content_type: str,
            filename: str = "",
            inline: bool = False,
            no_cache: bool = False,
        ) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            if no_cache:
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            if filename:
                disp = "inline" if inline else "attachment"
                self.send_header("Content-Disposition", f'{disp}; filename="{filename}"')
            self.end_headers()
            self.wfile.write(content)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                return data if isinstance(data, dict) else {}
            except json.JSONDecodeError:
                return {}

        def _get_session_token(self) -> str:
            raw_cookie = self.headers.get("Cookie", "")
            if not raw_cookie:
                return ""
            jar = http_cookies.SimpleCookie()
            try:
                jar.load(raw_cookie)
            except Exception:
                return ""
            morsel = jar.get("xi_session")
            return morsel.value if morsel else ""

        def _current_session(self) -> Optional[Dict[str, Any]]:
            return ctx.db.get_auth_session(self._get_session_token())

        def _require_auth(self) -> Optional[Dict[str, Any]]:
            sess = self._current_session()
            if not sess:
                self._send_json({"ok": False, "error": "Please sign in first."}, HTTPStatus.UNAUTHORIZED)
                return None
            return sess

        def _require_admin(self) -> Optional[Dict[str, Any]]:
            sess = self._require_auth()
            if not sess:
                return None
            if sess["role"] != "admin":
                self._send_json({"ok": False, "error": "Admin access required."}, HTTPStatus.FORBIDDEN)
                return None
            return sess

        def _student_perms(self, sess: Dict[str, Any]) -> Optional[Dict[str, Dict[str, Any]]]:
            if sess["role"] == "admin":
                return None
            return ctx.db.get_student_permissions()

        def _has_feature(self, perms: Optional[Dict[str, Dict[str, Any]]], tab_id: str, feat_key: str) -> bool:
            if perms is None:
                return True
            t = perms.get(tab_id, {})
            return bool(t.get("visible")) and bool(t.get("features", {}).get(feat_key))

        def _has_tab(self, perms: Optional[Dict[str, Dict[str, Any]]], tab_id: str) -> bool:
            return perms is None or bool(perms.get(tab_id, {}).get("visible"))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            def qparam(name: str, default: str = "") -> str:
                vals = qs.get(name)
                return vals[0] if vals else default

            if path in ("/", "/index.html"):
                return self._serve_static("index.html")
            if path.startswith("/static/"):
                return self._serve_static(path[len("/static/") :])

            if path == "/api/auth/me":
                sess = self._current_session()
                if not sess:
                    return self._send_json({"authenticated": False})
                return self._send_json(
                    {
                        "authenticated": True,
                        "user": {
                            "id": sess["user_id"],
                            "username": sess["username"],
                            "role": sess["role"],
                            "mfa_enabled": bool(sess["mfa_enabled"]),
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                    }
                )

            if path == "/api/bootstrap":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                anns = ctx.db.get_student_announcements()
                is_admin = sess["role"] == "admin"
                chapters: List[Dict[str, Any]] = []
                if is_admin or self._has_tab(perms, "chapters"):
                    chapters = ctx.db.get_chapters()
                    for ch in chapters:
                        ex_list = ctx.db.get_questions(chapter_id=ch["id"], source_type="book_exercise")
                        ch["exercise_count"] = len(ex_list)

                if not is_admin:
                    return self._send_json(
                        {
                            "user": {
                                "username": sess["username"],
                                "role": "student",
                                "mfa_enabled": False,
                            },
                            "permissions": perms,
                            "permission_schema": STUDENT_PERMISSION_SCHEMA,
                            "chapters": chapters,
                            "announcements_count": len(anns),
                            "new_biek_count": 0,
                            "pdf_files": [],
                            "settings": {},
                        }
                    )

                settings = load_settings(ctx.paths)
                ocr_ok, ocr_info = is_ocr_available(str(settings.get("tesseract_cmd", "")))
                pdf_files = [str(p) for p in sorted(ctx.paths.app_dir.glob("*.pdf"))]
                return self._send_json(
                    {
                        "user": {
                            "username": sess["username"],
                            "role": "admin",
                            "mfa_enabled": bool(sess["mfa_enabled"]),
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                        "settings": settings,
                        "schedule": ctx.scheduler.get_schedule_info(),
                        "chapters": chapters,
                        "announcements_count": len(anns),
                        "new_biek_count": ctx.db.count_new_biek_items(include_old=False),
                        "pdf_files": pdf_files,
                        "ocr_available": ocr_ok,
                        "ocr_info": ocr_info,
                        "book_import": ctx.book_state.snapshot(),
                    }
                )

            if path == "/api/admin/student-permissions":
                if not self._require_admin():
                    return
                return self._send_json(
                    {
                        "ok": True,
                        "permissions": ctx.db.get_student_permissions(),
                        "schema": STUDENT_PERMISSION_SCHEMA,
                    }
                )

            if path == "/api/announcements":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "announcements"):
                    return self._send_json({"ok": False, "error": "Announcements tab is disabled for students."}, HTTPStatus.FORBIDDEN)
                anns = ctx.db.get_student_announcements()
                if perms is not None and not self._has_feature(perms, "announcements", "view_links"):
                    for a in anns:
                        a["url"] = ""
                return self._send_json({"ok": True, "announcements": anns})

            if path == "/api/sources":
                if not self._require_admin():
                    return
                return self._send_json(load_sources(ctx.paths))

            if path == "/api/book/import-status":
                if not self._require_admin():
                    return
                return self._send_json(ctx.book_state.snapshot())

            if path.startswith("/api/chapters/"):
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "chapters"):
                    return self._send_json({"error": "Chapters tab is disabled for students."}, HTTPStatus.FORBIDDEN)
                parts = path.strip("/").split("/")
                if len(parts) == 3 and parts[2].isdigit():
                    cid = int(parts[2])
                    ch = ctx.db.get_chapter(cid)
                    if not ch:
                        return self._send_json({"error": "Chapter not found"}, 404)
                    # Chapter page shows Exercise Questions & Solutions only
                    ex_qs = ctx.db.get_questions(chapter_id=cid, source_type="book_exercise")
                    if not self._has_feature(perms, "chapters", "view_solutions"):
                        for q in ex_qs:
                            q["answer_text"] = ""
                    return self._send_json({"chapter": ch, "exercises": ex_qs})

            if path == "/api/biek":
                if not self._require_admin():
                    return
                # Strictly exclude 2026 and Old Book items
                items = ctx.db.get_biek_items(include_old=False)
                return self._send_json(
                    {
                        "items": items,
                        "new_count": ctx.db.count_new_biek_items(include_old=False),
                        "schedule": ctx.scheduler.get_schedule_info(),
                        "logs": ctx.db.get_scrape_logs(limit=15),
                    }
                )

            if path.startswith("/api/biek/") and path.endswith("/open-pdf"):
                if not self._require_admin():
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    item = ctx.db.get_biek_item(int(parts[2]))
                    if item and item.get("local_path") and Path(item["local_path"]).is_file():
                        lp = Path(item["local_path"])
                        return self._send_bytes(
                            lp.read_bytes(), "application/pdf", lp.name, inline=True
                        )
                    return self._send_json({"error": "PDF not downloaded yet"}, 404)

            if path == "/api/practice/topics":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "practice") and not self._has_tab(perms, "test"):
                    return self._send_json({"error": "Practice/Test topics disabled for students."}, HTTPStatus.FORBIDDEN)
                return self._send_json({"chapters": ctx.db.get_practice_topics_by_chapter()})

            if path == "/api/practice/imports":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "upload_pdf"):
                    return self._send_json({"ok": False, "error": "PDF upload is restricted by Admin."}, HTTPStatus.FORBIDDEN)
                tracked = ctx.db.get_practice_pdf_imports()
                tracked_refs = {item["source_ref"] for item in tracked}
                practice_refs = ctx.db.get_practice_source_refs()
                normalize_ref = lambda value: "".join(ch.lower() for ch in value if ch.isalnum())
                for pdf_path in ctx.paths.downloads_dir.glob("*.pdf"):
                    stem_key = normalize_ref(pdf_path.stem)
                    legacy_ref = next(
                        (ref for ref in practice_refs if ref not in tracked_refs and normalize_ref(ref) == stem_key),
                        None,
                    )
                    if legacy_ref:
                        count = ctx.db.count_practice_questions_by_source(legacy_ref)
                        ctx.db.register_practice_pdf_import(
                            legacy_ref, pdf_path.name, str(pdf_path.resolve()), count
                        )
                        tracked_refs.add(legacy_ref)
                return self._send_json({"imports": ctx.db.get_practice_pdf_imports()})

            if path == "/api/practice/questions":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "practice"):
                    return self._send_json({"ok": False, "error": "Practice tab is disabled for students."}, HTTPStatus.FORBIDDEN)
                ch_num_str = qparam("chapter_number")
                ch_num = int(ch_num_str) if ch_num_str.isdigit() else None
                qs = ctx.db.get_practice_questions(
                    chapter_number=ch_num,
                    topic_name=qparam("topic_name"),
                    category=qparam("category"),
                    question_type=qparam("question_type"),
                    search_text=qparam("q"),
                    source_ref=qparam("source_ref"),
                )
                if not self._has_feature(perms, "practice", "view_solutions"):
                    for q in qs:
                        q["answer_or_code"] = ""
                return self._send_json({"questions": qs})

            if path.startswith("/api/exports/"):
                sess = self._require_auth()
                if not sess:
                    return
                fname = urllib.parse.unquote(path[len("/api/exports/") :]).strip("/")
                if not fname or "/" in fname or "\\" in fname or ".." in fname:
                    return self._send_json({"error": "Invalid export file name"}, 400)
                target = (ctx.paths.exports_dir / fname).resolve()
                if (
                    not str(target).startswith(str(ctx.paths.exports_dir.resolve()))
                    or not target.is_file()
                ):
                    return self._send_json({"error": "Export file not found"}, 404)
                ext = target.suffix.lower()
                mime = (
                    "application/pdf"
                    if ext == ".pdf"
                    else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
                return self._send_bytes(target.read_bytes(), mime, target.name)

            if path.startswith("/api/diagram/"):
                if not self._require_auth():
                    return
                raw_name = urllib.parse.unquote(path[len("/api/diagram/") :]).strip("/")
                if raw_name.endswith(".svg"):
                    key = re.sub(r"[^A-Za-z0-9_]", "", raw_name[:-4])
                    svg_txt = render_diagram_svg(key)
                    if not svg_txt:
                        return self._send_json({"error": "Diagram not found"}, 404)
                    return self._send_bytes(svg_txt.encode("utf-8"), "image/svg+xml; charset=utf-8", inline=True)
                if raw_name.endswith(".png"):
                    key = re.sub(r"[^A-Za-z0-9_]", "", raw_name[:-4])
                    png_bytes = render_diagram_png(key)
                    if not png_bytes:
                        return self._send_json({"error": "Diagram not found"}, 404)
                    return self._send_bytes(png_bytes, "image/png", inline=True)

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/practice/upload-pdf":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "upload_pdf"):
                    return self._send_json(
                        {"ok": False, "error": "Uploading PDFs is restricted by Admin."},
                        HTTPStatus.FORBIDDEN,
                    )
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0 or length > 80 * 1024 * 1024:
                    return self._send_json(
                        {"ok": False, "error": "Please select a valid PDF file (max 80 MB)."}, 400
                    )
                raw_bytes = self.rfile.read(length)
                orig_name = urllib.parse.unquote(self.headers.get("X-Filename", "uploaded_questions.pdf"))
                safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(orig_name).stem).strip("_") or "uploaded_questions"
                dest = ctx.paths.downloads_dir / f"{safe_stem}.pdf"
                dest.write_bytes(raw_bytes)

                settings = load_settings(ctx.paths)
                try:
                    res = import_pdf_into_practice_and_chapters(
                        db=ctx.db,
                        pdf_path=dest,
                        source_name=Path(orig_name).stem,
                        tesseract_cmd=str(settings.get("tesseract_cmd", "")),
                        force_best_chapter=True,
                    )
                    ctx.db.register_practice_pdf_import(
                        Path(orig_name).stem,
                        Path(orig_name).name,
                        str(dest.resolve()),
                        int(res.get("total_extracted", 0)),
                    )
                    return self._send_json({"ok": True, **res})
                except Exception as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 500)

            body = self._read_json_body()

            # ---- Authentication Routes (Public) ----
            if path == "/api/auth/login":
                uname = str(body.get("username", "")).strip()
                pw = str(body.get("password", ""))
                mfa_code = str(body.get("mfa_code", "")).strip()
                user = ctx.db.authenticate_user_password(uname, pw)
                if not user:
                    return self._send_json({"ok": False, "error": "Invalid username or password."}, 401)
                if user["mfa_enabled"]:
                    if mfa_code:
                        if not verify_totp_code(user["mfa_secret"], mfa_code):
                            return self._send_json(
                                {"ok": False, "mfa_required": True, "error": "Invalid 6-digit Authenticator code."},
                                401,
                            )
                    else:
                        ctok = secrets.token_urlsafe(24)
                        now_ts = time.time()
                        with ctx._auth_lock:
                            ctx.mfa_challenges = {
                                k: v for k, v in ctx.mfa_challenges.items() if v["expires_ts"] > now_ts
                            }
                            ctx.mfa_challenges[ctok] = {
                                "user_id": int(user["id"]),
                                "expires_ts": now_ts + 300,
                            }
                        return self._send_json(
                            {
                                "ok": True,
                                "mfa_required": True,
                                "challenge_token": ctok,
                                "username": user["username"],
                            }
                        )
                raw_tok = ctx.db.create_auth_session(user)
                cookie_hdr = f"xi_session={raw_tok}; HttpOnly; SameSite=Lax; Path=/; Max-Age=86400"
                return self._send_json(
                    {
                        "ok": True,
                        "authenticated": True,
                        "user": {
                            "id": user["id"],
                            "username": user["username"],
                            "role": user["role"],
                            "mfa_enabled": bool(user["mfa_enabled"]),
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                    },
                    set_cookie=cookie_hdr,
                )

            if path == "/api/auth/login-mfa":
                ctok = str(body.get("challenge_token", "")).strip()
                mfa_code = str(body.get("mfa_code", "")).strip()
                with ctx._auth_lock:
                    chal = ctx.mfa_challenges.get(ctok)
                if not chal or chal["expires_ts"] <= time.time():
                    return self._send_json({"ok": False, "error": "MFA session expired. Please sign in again."}, 401)
                user = ctx.db.get_user_by_id(chal["user_id"])
                if not user or not verify_totp_code(user["mfa_secret"], mfa_code):
                    return self._send_json({"ok": False, "error": "Invalid 6-digit Authenticator code."}, 401)
                with ctx._auth_lock:
                    ctx.mfa_challenges.pop(ctok, None)
                raw_tok = ctx.db.create_auth_session(user)
                cookie_hdr = f"xi_session={raw_tok}; HttpOnly; SameSite=Lax; Path=/; Max-Age=86400"
                return self._send_json(
                    {
                        "ok": True,
                        "authenticated": True,
                        "user": {
                            "id": user["id"],
                            "username": user["username"],
                            "role": user["role"],
                            "mfa_enabled": bool(user["mfa_enabled"]),
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                    },
                    set_cookie=cookie_hdr,
                )

            if path == "/api/auth/logout":
                ctx.db.delete_auth_session(self._get_session_token())
                return self._send_json(
                    {"ok": True},
                    set_cookie="xi_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0",
                )

            # ---- Admin MFA & Password Settings ----
            if path == "/api/auth/mfa/setup":
                sess = self._require_admin()
                if not sess:
                    return
                secret = generate_totp_secret()
                ctx.db.set_user_pending_mfa(sess["user_id"], secret)
                uri = build_otpauth_uri(sess["username"], secret)
                qr_svg = render_qr_svg(uri, size_px=185)
                return self._send_json({"ok": True, "secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg})

            if path == "/api/auth/mfa/enable":
                sess = self._require_admin()
                if not sess:
                    return
                code = str(body.get("code", "")).strip()
                user = ctx.db.get_user_by_id(sess["user_id"])
                pending = (user.get("mfa_pending_secret") or "") if user else ""
                if not pending:
                    return self._send_json({"ok": False, "error": "Generate an Authenticator secret first."}, 400)
                if not verify_totp_code(pending, code):
                    return self._send_json({"ok": False, "error": "Invalid 6-digit code from Authenticator app."}, 400)
                ctx.db.enable_user_mfa(sess["user_id"], pending)
                return self._send_json({"ok": True, "mfa_enabled": True})

            if path == "/api/auth/mfa/disable":
                sess = self._require_admin()
                if not sess:
                    return
                cur_pw = str(body.get("current_password", ""))
                code = str(body.get("mfa_code", "")).strip()
                user = ctx.db.get_user_by_id(sess["user_id"])
                if not user or not user["mfa_enabled"]:
                    return self._send_json({"ok": False, "error": "Authenticator MFA is not currently enabled."}, 400)
                if not verify_password(cur_pw, user["password_hash"]) or not verify_totp_code(user["mfa_secret"], code):
                    return self._send_json({"ok": False, "error": "Invalid password or 6-digit MFA code."}, 403)
                ctx.db.disable_user_mfa(user["id"])
                return self._send_json({"ok": True, "mfa_enabled": False})

            if path == "/api/auth/verify-mfa":
                sess = self._require_admin()
                if not sess:
                    return
                code = str(body.get("mfa_code", "")).strip()
                user = ctx.db.get_user_by_id(sess["user_id"])
                if not user or not user["mfa_enabled"]:
                    return self._send_json(
                        {"ok": False, "error": "Set up and enable Authenticator (MFA) first."}, HTTPStatus.FORBIDDEN
                    )
                if not verify_totp_code(user["mfa_secret"], code):
                    return self._send_json({"ok": False, "error": "Invalid 6-digit Authenticator code."}, HTTPStatus.FORBIDDEN)
                ctx.db.mark_session_mfa_verified(self._get_session_token(), seconds=300)
                return self._send_json({"ok": True, "mfa_verified": True})

            if path == "/api/auth/change-password":
                sess = self._require_admin()
                if not sess:
                    return
                user = ctx.db.get_user_by_id(sess["user_id"])
                if not user or not user["mfa_enabled"]:
                    return self._send_json(
                        {
                            "ok": False,
                            "mfa_required": True,
                            "error": "Please set up and enable Authenticator (MFA) first before changing your password.",
                        },
                        HTTPStatus.FORBIDDEN,
                    )
                mfa_code = str(body.get("mfa_code", "")).strip()
                now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                window_ok = bool(sess.get("mfa_verified_until")) and str(sess["mfa_verified_until"]) > now_iso
                code_ok = bool(mfa_code) and verify_totp_code(user["mfa_secret"], mfa_code)
                if not (window_ok or code_ok):
                    return self._send_json(
                        {
                            "ok": False,
                            "mfa_required": True,
                            "error": "MFA verification is required first. Enter your 6-digit Authenticator code.",
                        },
                        HTTPStatus.FORBIDDEN,
                    )
                cur_pw = str(body.get("current_password", ""))
                new_pw = str(body.get("new_password", ""))
                if not verify_password(cur_pw, user["password_hash"]):
                    return self._send_json({"ok": False, "error": "Current password is incorrect."}, 400)
                if len(new_pw) < 4:
                    return self._send_json({"ok": False, "error": "New password must be at least 4 characters."}, 400)
                ctx.db.update_user_password(user["id"], new_pw)
                ctx.db.clear_session_mfa_verified(self._get_session_token())
                return self._send_json({"ok": True, "message": "Admin password updated securely (stored as salted hash)."})

            if path == "/api/admin/reset-student-password":
                sess = self._require_admin()
                if not sess:
                    return
                admin_user = ctx.db.get_user_by_id(sess["user_id"])
                if admin_user and admin_user["mfa_enabled"]:
                    mfa_code = str(body.get("mfa_code", "")).strip()
                    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    window_ok = bool(sess.get("mfa_verified_until")) and str(sess["mfa_verified_until"]) > now_iso
                    code_ok = bool(mfa_code) and verify_totp_code(admin_user["mfa_secret"], mfa_code)
                    if not (window_ok or code_ok):
                        return self._send_json(
                            {"ok": False, "mfa_required": True, "error": "Verify your 6-digit MFA code first."},
                            HTTPStatus.FORBIDDEN,
                        )
                new_pw = str(body.get("new_password", ""))
                if len(new_pw) < 4:
                    return self._send_json({"ok": False, "error": "Student password must be at least 4 characters."}, 400)
                student_user = ctx.db.get_user("student")
                if not student_user:
                    return self._send_json({"ok": False, "error": "Student account not found."}, 404)
                ctx.db.update_user_password(student_user["id"], new_pw)
                return self._send_json({"ok": True, "message": "Student password updated (stored as salted hash)."})

            if path == "/api/admin/student-permissions":
                if not self._require_admin():
                    return
                perms = ctx.db.save_student_permissions(body.get("permissions"))
                return self._send_json({"ok": True, "permissions": perms})

            # ---- Practice PDF Imports & Questions ----
            if path.startswith("/api/practice/imports/") and path.endswith("/delete"):
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "upload_pdf"):
                    return self._send_json({"ok": False, "error": "Restricted by Admin."}, HTTPStatus.FORBIDDEN)
                import_id_text = path.strip("/").split("/")[-2]
                if not import_id_text.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid PDF import."}, 400)
                record = ctx.db.delete_practice_pdf_import(int(import_id_text))
                if not record:
                    return self._send_json({"ok": False, "error": "PDF import not found."}, 404)
                stored = Path(record["stored_path"]).resolve()
                if stored.parent == ctx.paths.downloads_dir.resolve() and stored.is_file():
                    stored.unlink()
                return self._send_json({"ok": True, "removed": record["original_name"]})

            if path.startswith("/api/practice/questions/") and path.endswith("/move"):
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "move_questions"):
                    return self._send_json({"ok": False, "error": "Moving questions is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                qid_txt = path.strip("/").split("/")[-2]
                if not qid_txt.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid question ID."}, 400)
                ch_num = int(body.get("chapter_number", 0))
                topic_name = str(body.get("topic_name", "")).strip()
                ok, err = ctx.db.move_practice_question(int(qid_txt), ch_num, topic_name)
                return self._send_json({"ok": ok, "error": err}, 200 if ok else 400)

            if path.startswith("/api/practice/questions/") and path.endswith("/update"):
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "move_questions"):
                    return self._send_json({"ok": False, "error": "Editing/moving questions is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                question_id_text = path.strip("/").split("/")[-2]
                if not question_id_text.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid question."}, 400)
                qid = int(question_id_text)
                chapter_number = int(body.get("chapter_number", 0))
                topic_name = str(body.get("topic_name", "")).strip()
                question_text = str(body.get("question_text", "")).strip()
                question_type = str(body.get("question_type", "Short"))
                category = str(body.get("category", "Theory"))
                if not topic_name or not question_text or question_type not in ("MCQ", "Short", "Long"):
                    return self._send_json({"ok": False, "error": "Enter a topic, question, and valid question type."}, 400)
                chapter = next((c for c in ctx.db.get_chapters() if int(c["chapter_number"]) == chapter_number), None)
                if not chapter:
                    return self._send_json({"ok": False, "error": "Select a valid chapter."}, 400)
                qhash = hashlib.sha256(
                    f"{chapter_number}|{topic_name}|{question_text}".lower().encode("utf-8")
                ).hexdigest()[:24]
                marks = 1 if question_type == "MCQ" else (10 if question_type == "Long" else 3)
                updated = ctx.db.update_practice_question(
                    qid,
                    {
                        "chapter_id": chapter["id"], "chapter_number": chapter_number,
                        "topic_name": topic_name, "category": category,
                        "question_type": question_type, "marks": marks,
                        "question_text": question_text,
                        "options": body.get("options", []),
                        "answer_or_code": str(body.get("answer_or_code", "")),
                        "normalized_hash": qhash,
                    },
                )
                return self._send_json({"ok": updated, "error": "A matching question already exists." if not updated else ""})

            if path.startswith("/api/practice/questions/") and path.endswith("/delete"):
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "delete_questions"):
                    return self._send_json({"ok": False, "error": "Deleting questions is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                question_id_text = path.strip("/").split("/")[-2]
                if not question_id_text.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid question."}, 400)
                return self._send_json({"ok": ctx.db.delete_practice_question(int(question_id_text))})

            if path == "/api/practice/source/delete":
                if not self._require_admin():
                    return
                source_ref = str(body.get("source_ref", "")).strip()
                if not source_ref:
                    return self._send_json({"ok": False, "error": "Select a question source first."}, 400)
                deleted = ctx.db.delete_practice_questions_by_source(source_ref)
                return self._send_json({"ok": True, "deleted": deleted})

            if path == "/api/settings":
                if not self._require_admin():
                    return
                settings = load_settings(ctx.paths)
                for key in (
                    "auto_check_on_startup",
                    "daily_scrape_enabled",
                    "daily_scrape_interval_hours",
                    "tesseract_cmd",
                ):
                    if key in body:
                        settings[key] = body[key]
                save_settings(ctx.paths, settings)
                return self._send_json({"ok": True, "settings": settings})

            if path == "/api/sources":
                if not self._require_admin():
                    return
                if "sources" in body and isinstance(body["sources"], list):
                    cfg = load_sources(ctx.paths)
                    cfg["sources"] = body["sources"]
                    save_sources(ctx.paths, cfg)
                    return self._send_json({"ok": True, "sources": cfg})
                return self._send_json({"ok": False, "error": "Invalid sources payload"}, 400)

            if path == "/api/book/load-pdf":
                if not self._require_admin():
                    return
                pdf_path = str(body.get("pdf_path", "")).strip()
                extract_full = bool(body.get("extract_full", True))
                if not pdf_path or not Path(pdf_path).is_file():
                    return self._send_json({"ok": False, "error": "PDF file not found."}, 400)
                settings = load_settings(ctx.paths)
                settings["book_pdf_path"] = pdf_path
                save_settings(ctx.paths, settings)
                started = ctx.start_book_import_thread(pdf_path, extract_full=extract_full)
                return self._send_json(
                    {
                        "ok": started,
                        "message": "Book import started." if started else "Book import already running.",
                    }
                )

            if path == "/api/book/load-toc":
                if not self._require_admin():
                    return
                toc_text = str(body.get("toc_text", "")).strip()
                chapters = parse_toc_from_text(toc_text)
                if not chapters:
                    return self._send_json(
                        {
                            "ok": False,
                            "error": "Could not detect chapters. Try lines like: '1  Computer Systems  01 - 70'.",
                        },
                        400,
                    )
                ctx.db.replace_chapters_from_book(chapters)
                populate_practice_questions_for_chapters(ctx.db)
                return self._send_json({"ok": True, "chapters": ctx.db.get_chapters()})

            if path.startswith("/api/chapters/"):
                if not self._require_admin():
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    cid = int(parts[2])
                    action = parts[3]
                    if action == "bookmark":
                        ctx.db.set_chapter_bookmark(cid, bool(body.get("bookmarked", False)))
                        return self._send_json({"ok": True})
                    if action == "rescan":
                        settings = load_settings(ctx.paths)
                        pdf_path = str(settings.get("book_pdf_path", ""))
                        if not pdf_path or not Path(pdf_path).is_file():
                            return self._send_json({"ok": False, "error": "Load the textbook PDF first."}, 400)
                        started = ctx.start_book_import_thread(
                            pdf_path, extract_full=True, single_chapter_id=cid
                        )
                        return self._send_json({"ok": started})

            if path == "/api/biek/check-now":
                if not self._require_admin():
                    return
                if ctx.scheduler.is_running_scrape:
                    return self._send_json({"ok": False, "message": "Scrape already running."})
                threading.Thread(
                    target=lambda: ctx.scheduler.run_now(trigger_type="manual"),
                    daemon=True,
                ).start()
                return self._send_json({"ok": True, "message": "Checking BIEK in background..."})

            if path == "/api/biek/mark-all-seen":
                if not self._require_admin():
                    return
                ctx.db.mark_all_biek_seen()
                return self._send_json({"ok": True})

            if path.startswith("/api/biek/"):
                if not self._require_admin():
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    iid = int(parts[2])
                    action = parts[3]
                    if action == "seen":
                        ctx.db.mark_biek_item_seen(iid)
                        return self._send_json({"ok": True})
                    if action == "override":
                        label = body.get("label")
                        if label not in ("NEW BOOK", "OLD BOOK", "UNSURE", None):
                            return self._send_json({"ok": False, "error": "Invalid label"}, 400)
                        ctx.db.set_item_manual_label(iid, label)
                        return self._send_json({"ok": True})
                    if action == "delete":
                        deleted = ctx.db.delete_biek_item(iid)
                        return self._send_json({"ok": deleted})
                    if action == "move-to-students":
                        ann = ctx.db.publish_biek_to_announcements(iid)
                        if not ann:
                            return self._send_json({"ok": False, "error": "BIEK item not found."}, 404)
                        return self._send_json({"ok": True, "announcement": ann})
                    if action == "unpublish-students":
                        removed = ctx.db.unpublish_biek_announcement(iid)
                        return self._send_json({"ok": removed})
                    if action == "download":
                        item = ctx.db.get_biek_item(iid)
                        if not item:
                            return self._send_json({"ok": False, "error": "Item not found"}, 404)
                        settings = load_settings(ctx.paths)
                        scraper = PoliteScraper(ctx.paths, ctx.db)
                        ok, msg, added = scraper.download_and_parse_item(
                            item, custom_tesseract_path=str(settings.get("tesseract_cmd", ""))
                        )
                        return self._send_json({"ok": ok, "message": msg, "questions_added": added})

            if path.startswith("/api/announcements/") and path.endswith("/delete"):
                if not self._require_admin():
                    return
                aid = path.strip("/").split("/")[-2]
                if not aid.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid announcement."}, 400)
                return self._send_json({"ok": ctx.db.remove_student_announcement(int(aid))})

            if path == "/api/practice/add":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "add_questions"):
                    return self._send_json({"ok": False, "error": "Adding questions is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                ch_num = int(body.get("chapter_number", 0))
                topic_name = str(body.get("topic_name", "")).strip()
                qtext = str(body.get("question_text", "")).strip()
                if not topic_name or not qtext:
                    return self._send_json(
                        {"ok": False, "error": "Topic name and question text are required."}, 400
                    )
                ch_id = None
                for c in ctx.db.get_chapters():
                    if c["chapter_number"] == ch_num:
                        ch_id = c["id"]
                        break
                h = hashlib.sha256(f"{ch_num}|{topic_name}|{qtext}".lower().encode("utf-8")).hexdigest()[:24]
                inserted = ctx.db.add_practice_question_if_unique(
                    {
                        "chapter_id": ch_id,
                        "chapter_number": ch_num,
                        "topic_name": topic_name,
                        "category": body.get("category", "Theory"),
                        "question_type": body.get("question_type", "Short"),
                        "marks": int(body.get("marks", 3)),
                        "question_text": qtext,
                        "options": body.get("options", []),
                        "answer_or_code": str(body.get("answer_or_code", "")),
                        "source_ref": "Teacher Added",
                        "normalized_hash": h,
                    }
                )
                return self._send_json({"ok": inserted is not None, "id": inserted})

            if path == "/api/test/generate":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "test"):
                    return self._send_json({"ok": False, "error": "Make a Test is disabled for students."}, HTTPStatus.FORBIDDEN)
                paper = self._build_test_from_topics(body)
                if paper is None:
                    return self._send_json(
                        {"ok": False, "error": "Please select at least one chapter or topic."}, 400
                    )
                ctx.last_generated_paper = paper
                ctx.last_test_sig = json.dumps(
                    {
                        "topics": body.get("topics") or [],
                        "chapter_numbers": body.get("chapter_numbers") or [],
                        "title": body.get("title", ""),
                        "institute": body.get("institute", ""),
                        "teacher_name": body.get("teacher_name", ""),
                        "shuffle": bool(body.get("shuffle", True)),
                    },
                    sort_keys=True,
                )
                can_key = self._has_feature(perms, "test", "show_answer_key")
                return self._send_json(
                    {
                        "ok": True,
                        "total_marks": paper["total_marks"],
                        "paper_html": render_test_preview_html(paper, include_key=False),
                        "key_html": render_test_preview_html(paper, include_key=True) if can_key else "",
                        "can_view_key": can_key,
                    }
                )

            if path == "/api/export/test":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "test", "export_files"):
                    return self._send_json({"ok": False, "error": "Downloading tests is disabled for students."}, HTTPStatus.FORBIDDEN)
                fmt = str(body.get("format", "docx")).lower()
                as_link = bool(body.get("as_link", False))
                sig = json.dumps(
                    {
                        "topics": body.get("topics") or [],
                        "chapter_numbers": body.get("chapter_numbers") or [],
                        "title": body.get("title", ""),
                        "institute": body.get("institute", ""),
                        "teacher_name": body.get("teacher_name", ""),
                        "shuffle": bool(body.get("shuffle", True)),
                    },
                    sort_keys=True,
                )
                if ctx.last_generated_paper and (
                    ctx.last_test_sig == sig
                    or not (body.get("topics") or body.get("chapter_numbers"))
                ):
                    paper = ctx.last_generated_paper
                else:
                    paper = self._build_test_from_topics(body)
                if not paper:
                    return self._send_json({"ok": False, "error": "Select at least one chapter or topic first."}, 400)
                ctx.last_generated_paper = paper
                ctx.last_test_sig = sig
                can_key = self._has_feature(perms, "test", "show_answer_key")
                return self._export_file_response(
                    fmt=fmt,
                    prefix="Class_XI_CS_Paper",
                    docx_fn=lambda p: export_test_to_docx(paper, p, include_key=can_key),
                    pdf_fn=lambda p: export_test_to_pdf(paper, p),
                    as_link=as_link,
                )

            if path == "/api/export/chapter":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "chapters", "export_files"):
                    return self._send_json({"ok": False, "error": "Exporting chapters is disabled for students."}, HTTPStatus.FORBIDDEN)
                fmt = str(body.get("format", "docx")).lower()
                as_link = bool(body.get("as_link", False))
                try:
                    cid = int(body.get("chapter_id") or 0)
                except (TypeError, ValueError):
                    cid = 0
                ch = ctx.db.get_chapter(cid) if cid > 0 else None
                if not ch:
                    return self._send_json({"ok": False, "error": "Please open a chapter first before exporting."}, 404)
                qs = ctx.db.get_questions(chapter_id=cid, source_type="book_exercise")
                if not self._has_feature(perms, "chapters", "view_solutions"):
                    for q in qs:
                        q["answer_text"] = ""
                    title = f"Class XI CS — Chapter {ch['chapter_number']}: {ch['title']} (Exercises)"
                else:
                    title = f"Class XI CS — Chapter {ch['chapter_number']}: {ch['title']} (Exercises & Solutions)"
                return self._export_file_response(
                    fmt=fmt,
                    prefix=f"Chapter_{ch['chapter_number']}_Exercises",
                    docx_fn=lambda p: export_question_bank_to_docx(title, qs, p, chapter_info=ch),
                    pdf_fn=lambda p: export_question_bank_to_pdf(title, qs, p, chapter_info=ch),
                    as_link=as_link,
                )

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def _build_test_from_topics(self, body: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            """
            Select questions matching the user's chosen Chapters & Topics, then build a paper
            following the exact BIEK Model Paper 2027 Onwards format (60 Subjective + 15 MCQ).
            """
            selected_topics = body.get("topics") or []
            selected_ch_nums = {
                int(c) for c in (body.get("chapter_numbers") or []) if str(c).isdigit()
            }

            all_practice = ctx.db.get_practice_questions()
            all_bank = ctx.db.get_questions()
            combined_fallback: List[Dict[str, Any]] = []
            for p in all_practice:
                combined_fallback.append(
                    {
                        "question_type": p["question_type"],
                        "question_text": p["question_text"],
                        "options": p.get("options", []),
                        "answer_text": p.get("answer_or_code", ""),
                        "chapter_number": p["chapter_number"],
                        "topic_name": p["topic_name"],
                    }
                )
            for q in all_bank:
                combined_fallback.append(
                    {
                        "question_type": q["question_type"],
                        "question_text": q["question_text"],
                        "options": q.get("options", []),
                        "answer_text": q.get("answer_text", ""),
                        "chapter_number": q.get("chapter_number") or 0,
                        "topic_name": q.get("topic_name", ""),
                    }
                )

            if not combined_fallback:
                return None

            topic_pairs = {
                (int(t["chapter_number"]), str(t["topic_name"]))
                for t in selected_topics
                if "chapter_number" in t and "topic_name" in t
            }
            if not topic_pairs and not selected_ch_nums:
                return None

            selected_pool = [
                q
                for q in combined_fallback
                if (q["chapter_number"], q["topic_name"]) in topic_pairs
                or (not topic_pairs and q["chapter_number"] in selected_ch_nums)
            ]

            ch_nums_from_topics = {p[0] for p in topic_pairs} | selected_ch_nums
            chapter_fallback = [
                q for q in combined_fallback if q["chapter_number"] in ch_nums_from_topics
            ] or combined_fallback

            if not selected_pool:
                selected_pool = chapter_fallback

            return build_test_paper(
                selected_questions=selected_pool,
                chapter_questions=chapter_fallback,
                fallback_questions=combined_fallback,
                title=str(body.get("title", "COMPUTER SCIENCE PAPER – I")),
                institute=str(body.get("institute", "SIR WAJID GROUP COACHING")),
                teacher_name=str(body.get("teacher_name", "Sir Muhammad Arham")),
                shuffle=bool(body.get("shuffle", True)),
            )

        def _export_file_response(
            self, fmt: str, prefix: str, docx_fn, pdf_fn, as_link: bool = False
        ) -> None:
            ext = "pdf" if fmt == "pdf" else "docx"
            mime = (
                "application/pdf"
                if ext == "pdf"
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
            try:
                if as_link:
                    ctx.paths.exports_dir.mkdir(parents=True, exist_ok=True)
                    fname = f"{prefix}_{int(time.time() * 1000)}.{ext}"
                    out_file = ctx.paths.exports_dir / fname
                    if ext == "pdf":
                        pdf_fn(out_file)
                    else:
                        docx_fn(out_file)
                    return self._send_json(
                        {
                            "ok": True,
                            "url": f"/api/exports/{urllib.parse.quote(fname)}",
                            "filename": fname,
                            "size": out_file.stat().st_size,
                        }
                    )

                with tempfile.TemporaryDirectory() as tmp:
                    out_file = Path(tmp) / f"{prefix}.{ext}"
                    if ext == "pdf":
                        pdf_fn(out_file)
                    else:
                        docx_fn(out_file)
                    return self._send_bytes(out_file.read_bytes(), mime, f"{prefix}.{ext}")
            except Exception as exc:
                return self._send_json({"ok": False, "error": f"Export failed: {exc}"}, 500)

        def _serve_static(self, rel_path: str) -> None:
            safe_rel = Path(rel_path).as_posix().lstrip("/")
            target = (ctx.paths.static_dir / safe_rel).resolve()
            if not str(target).startswith(str(ctx.paths.static_dir.resolve())) or not target.is_file():
                return self._send_json({"error": "File not found"}, 404)
            mime, _ = mimetypes.guess_type(str(target))
            self._send_bytes(target.read_bytes(), mime or "application/octet-stream", no_cache=True)

    return AppHandler


def pick_free_port(preferred: int = 8000) -> int:
    for port in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return 8000


def create_server(paths: AppPaths, db: Database, port: int = 8000) -> tuple[ThreadingHTTPServer, int, AppContext]:
    scheduler = DailyScraperScheduler(paths, db)
    ctx = AppContext(paths, db, scheduler)
    ctx.initialize_local_data()
    actual_port = pick_free_port(port)
    server = ThreadingHTTPServer(("127.0.0.1", actual_port), make_handler(ctx))
    return server, actual_port, ctx
