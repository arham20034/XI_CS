"""
web_server.py
Localhost HTTP web server (using Python's built-in ThreadingHTTPServer) serving
the White & Light Blue web UI and JSON API for the Class XI CS Organiser.
"""

from __future__ import annotations

import hashlib
import ast
import json
import mimetypes
import os
import pprint
import re
import secrets
import socket
import tempfile
import threading
import time
import urllib.parse
import requests
from datetime import datetime
from http import HTTPStatus, cookies as http_cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from app_config import AppPaths, load_settings, load_sources, save_settings, save_sources
from answer_criteria import (
    build_ai_criteria_prompt,
    validate_and_normalize_ai_solution,
)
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
from cloud_storage import SupabaseStorage
from exporter import (
    build_test_paper,
    export_question_bank_to_docx,
    export_question_bank_to_pdf,
    export_test_to_docx,
    export_test_to_pdf,
    export_model_paper_solutions_to_pdf,
    render_test_preview_html,
)
from pdf_extractor import is_ocr_available
from practice_bank import (
    _pick_best_topic,
    import_local_model_paper_if_present,
    import_pdf_into_practice_and_chapters,
    populate_practice_questions_for_chapters,
)
from question_parser import are_same_concept_questions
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
        self.storage = SupabaseStorage()
        self.book_state = BookImportState()
        self.last_generated_papers: List[Dict[str, Any]] = []
        self.last_test_sig: Optional[str] = None

    def initialize_local_data(self) -> None:
        """
        On startup:
        - Clean any old-book or 2026 items from BIEK feed.
        - Load textbook TOC automatically if chapters are missing or incomplete.
        - Populate genuine book Exercise questions + solutions, BIEK 2027 Model Paper
          questions, and Topic Practice questions (Theory & Coding).
        """
        # Supabase already owns canonical content. Re-importing every curated
        # question over the network on each desktop launch is slow and redundant.
        if self.db.is_postgres:
            return

        settings = load_settings(self.paths, self.db)
        tess = str(settings.get("tesseract_cmd", ""))

        self.db.reclassify_and_clean_biek_items()

        existing_chapters = self.db.get_chapters()
        if not self.paths.serverless and len(existing_chapters) <= 1:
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
                        save_settings(self.paths, settings, self.db)
                except Exception:
                    pass

        populate_practice_questions_for_chapters(self.db)
        if not self.paths.serverless:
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
            settings = load_settings(self.paths, self.db)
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
            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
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
                            "center_name": sess.get("center_name", ""),
                            "mfa_enabled": bool(sess["mfa_enabled"]) if sess["role"] == "admin" else False,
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
                    chapters = [
                        {
                            "id": chapter["id"],
                            "chapter_number": chapter["chapter_number"],
                            "title": chapter["title"],
                            "question_count": chapter.get("question_count", 0),
                            "exercise_count": chapter.get("practice_count", 0),
                            "is_bookmarked": chapter.get("is_bookmarked", False),
                        }
                        for chapter in ctx.db.get_chapters()
                    ]

                if not is_admin:
                    return self._send_json(
                        {
                            "user": {
                                "username": sess["username"],
                                "role": "student",
                                "center_name": sess.get("center_name", ""),
                                "mfa_enabled": False,
                            },
                            "permissions": perms,
                            "permission_schema": STUDENT_PERMISSION_SCHEMA,
                            "chapters": chapters,
                            "announcements_count": len(anns),
                            "new_biek_count": 0,
                            "pdf_files": [],
                            "settings": {},
                            "serverless": ctx.paths.serverless,
                        }
                    )

                settings = load_settings(ctx.paths, ctx.db)
                ocr_ok, ocr_info = is_ocr_available(str(settings.get("tesseract_cmd", "")))
                pdf_files = (
                    []
                    if getattr(ctx.paths, "cloud_only", ctx.paths.serverless)
                    else [str(p) for p in sorted(ctx.paths.app_dir.glob("*.pdf"))]
                )
                return self._send_json(
                    {
                        "user": {
                            "username": sess["username"],
                            "role": "admin",
                            "center_name": sess.get("center_name", ""),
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
                        "serverless": ctx.paths.serverless,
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

            if path == "/api/admin/students":
                if not self._require_admin():
                    return
                return self._send_json(
                    {
                        "ok": True,
                        "students": ctx.db.get_student_accounts(),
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
                        if str(a.get("pdf_url") or "").lower().startswith("http"):
                            a["pdf_url"] = ""
                return self._send_json({"ok": True, "announcements": anns})

            if path == "/api/sources":
                if not self._require_admin():
                    return
                return self._send_json(load_sources(ctx.paths, ctx.db))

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
                sess = self._require_auth()
                if not sess:
                    return
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    item_id = int(parts[2])
                    if sess["role"] != "admin":
                        perms = self._student_perms(sess)
                        if not self._has_tab(perms, "announcements") or not ctx.db.is_biek_published_to_students(item_id):
                            return self._send_json({"error": "This PDF is not available to students."}, HTTPStatus.FORBIDDEN)
                    item = ctx.db.get_biek_item(item_id)
                    if item and item.get("local_path"):
                        if SupabaseStorage.is_reference(item["local_path"]):
                            try:
                                if ctx.paths.serverless:
                                    signed_url = ctx.storage.create_signed_download(item["local_path"])
                                    self.send_response(HTTPStatus.FOUND)
                                    self.send_header("Location", signed_url)
                                    self.send_header("Content-Length", "0")
                                    self.end_headers()
                                    return
                                content = ctx.storage.download(item["local_path"])
                                fname = Path(SupabaseStorage._parse_reference(item["local_path"])[1]).name
                                return self._send_bytes(content, "application/pdf", fname, inline=True)
                            except Exception as exc:
                                return self._send_json({"error": f"Could not retrieve PDF: {exc}"}, 503)
                        lp = Path(item["local_path"])
                        if not lp.is_file():
                            return self._send_json({"error": "PDF file is not available"}, 404)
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

            if path == "/api/model-solutions":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "model_solutions"):
                    return self._send_json({"ok": False, "error": "Model Paper Solutions are hidden by Admin."}, HTTPStatus.FORBIDDEN)
                ch_str = qparam("chapter_number")
                ch_filter = int(ch_str) if ch_str.isdigit() else 0
                questions = self._get_model_paper_solutions()
                if ch_filter > 0:
                    questions = [q for q in questions if int(q.get("chapter_number") or 0) == ch_filter]
                return self._send_json({"ok": True, "questions": questions})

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
                if not getattr(ctx.paths, "cloud_only", ctx.paths.serverless):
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
                if ctx.paths.serverless or (getattr(ctx.paths, "cloud_only", False) and ctx.storage.enabled):
                    return self._send_json({"error": "Hosted exports are served from Supabase Storage."}, 404)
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
                if ctx.paths.serverless:
                    return self._send_json(
                        {"ok": False, "error": "Hosted PDF uploads must use the Supabase Storage upload flow."},
                        400,
                    )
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
                use_cloud_storage = getattr(ctx.paths, "cloud_only", False) and ctx.storage.enabled
                temp_ws = None
                if use_cloud_storage:
                    temp_ws = tempfile.TemporaryDirectory(prefix="xi-upload-")
                    dest = Path(temp_ws.name) / f"{safe_stem}.pdf"
                else:
                    dest = ctx.paths.downloads_dir / f"{safe_stem}.pdf"
                dest.write_bytes(raw_bytes)
                stored_path = str(dest.resolve())
                if use_cloud_storage:
                    try:
                        stored_path = ctx.storage.upload(
                            f"practice-imports/{safe_stem}-{time.time_ns()}.pdf", raw_bytes, "application/pdf"
                        )
                    except Exception as exc:
                        temp_ws.cleanup()
                        return self._send_json({"ok": False, "error": f"Could not store PDF: {exc}"}, 503)

                settings = load_settings(ctx.paths, ctx.db)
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
                        stored_path,
                        int(res.get("total_extracted", 0)),
                    )
                    return self._send_json({"ok": True, **res})
                except Exception as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 500)
                finally:
                    if temp_ws is not None:
                        temp_ws.cleanup()

            body = self._read_json_body()

            # ---- Authentication Routes (Public) ----
            if path == "/api/auth/login":
                uname = str(body.get("username", "")).strip()
                pw = str(body.get("password", ""))
                mfa_code = str(body.get("mfa_code", "")).strip()
                user = ctx.db.authenticate_user_password(uname, pw)
                if not user:
                    return self._send_json({"ok": False, "error": "Invalid username or password."}, 401)
                if user["role"] == "admin" and user["mfa_enabled"]:
                    if mfa_code:
                        if not verify_totp_code(user["mfa_secret"], mfa_code):
                            return self._send_json(
                                {"ok": False, "mfa_required": True, "error": "Invalid 6-digit Authenticator code."},
                                401,
                            )
                    else:
                        ctok = secrets.token_urlsafe(24)
                        now_ts = time.time()
                        ctx.db.create_mfa_challenge(ctok, int(user["id"]), now_ts + 300)
                        return self._send_json(
                            {
                                "ok": True,
                                "mfa_required": True,
                                "challenge_token": ctok,
                                "username": user["username"],
                            }
                        )
                raw_tok = ctx.db.create_auth_session(user)
                secure_cookie = "; Secure" if os.environ.get("VERCEL") else ""
                cookie_hdr = f"xi_session={raw_tok}; HttpOnly; SameSite=Lax; Path=/{secure_cookie}; Max-Age=86400"
                return self._send_json(
                    {
                        "ok": True,
                        "authenticated": True,
                        "user": {
                            "id": user["id"],
                            "username": user["username"],
                            "role": user["role"],
                            "center_name": user.get("center_name", ""),
                            "mfa_enabled": bool(user["mfa_enabled"]) if user["role"] == "admin" else False,
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                    },
                    set_cookie=cookie_hdr,
                )

            if path == "/api/auth/login-mfa":
                ctok = str(body.get("challenge_token", "")).strip()
                mfa_code = str(body.get("mfa_code", "")).strip()
                chal = ctx.db.get_mfa_challenge(ctok)
                if not chal:
                    return self._send_json({"ok": False, "error": "MFA session expired. Please sign in again."}, 401)
                user = ctx.db.get_user_by_id(chal["user_id"])
                if not user or user.get("role") != "admin" or not verify_totp_code(user["mfa_secret"], mfa_code):
                    return self._send_json({"ok": False, "error": "Invalid 6-digit Authenticator code."}, 401)
                ctx.db.delete_mfa_challenge(ctok)
                raw_tok = ctx.db.create_auth_session(user)
                secure_cookie = "; Secure" if os.environ.get("VERCEL") else ""
                cookie_hdr = f"xi_session={raw_tok}; HttpOnly; SameSite=Lax; Path=/{secure_cookie}; Max-Age=86400"
                return self._send_json(
                    {
                        "ok": True,
                        "authenticated": True,
                        "user": {
                            "id": user["id"],
                            "username": user["username"],
                            "role": user["role"],
                            "center_name": user.get("center_name", ""),
                            "mfa_enabled": bool(user["mfa_enabled"]),
                        },
                        "permissions": ctx.db.get_student_permissions(),
                        "permission_schema": STUDENT_PERMISSION_SCHEMA,
                    },
                    set_cookie=cookie_hdr,
                )

            if path == "/api/auth/signup":
                uname = str(body.get("username", "")).strip()
                pw = str(body.get("password", ""))
                center_name = str(body.get("center_name", "")).strip()
                security_code = str(body.get("security_code", "")).strip()
                ok, msg, new_user = ctx.db.create_student_user(uname, pw, center_name, security_code)
                if not ok or not new_user:
                    low_msg = msg.lower()
                    status = HTTPStatus.CONFLICT if ("exists" in low_msg or "already taken" in low_msg) else HTTPStatus.BAD_REQUEST
                    return self._send_json({"ok": False, "error": msg}, status)
                return self._send_json(
                    {
                        "ok": True,
                        "message": msg,
                        "user": {
                            "id": new_user["id"],
                            "username": new_user["username"],
                            "role": "student",
                            "center_name": new_user.get("center_name", center_name),
                            "mfa_enabled": False,
                        },
                    },
                    HTTPStatus.CREATED,
                )

            if path == "/api/auth/student-reset-password":
                sess = self._current_session()
                uname = str(body.get("username", "")).strip()
                if not uname and sess and sess.get("role") == "student":
                    uname = str(sess.get("username") or "").strip()
                security_code = str(body.get("security_code", "")).strip()
                new_pw = str(body.get("new_password", ""))
                confirm_pw = body.get("confirm_password")
                if confirm_pw is not None and str(confirm_pw) != new_pw:
                    return self._send_json({"ok": False, "error": "New password and confirmation do not match."}, 400)
                stay_logged_in = bool(
                    sess
                    and sess.get("role") == "student"
                    and uname.lower() == str(sess.get("username") or "").lower()
                )
                ok, msg = ctx.db.reset_student_password_with_security_code(
                    uname,
                    security_code,
                    new_pw,
                    clear_sessions=not stay_logged_in,
                )
                if not ok:
                    return self._send_json({"ok": False, "error": msg}, 400)
                return self._send_json({"ok": True, "message": msg})

            if path == "/api/auth/logout":
                ctx.db.delete_auth_session(self._get_session_token())
                return self._send_json(
                    {"ok": True},
                    set_cookie=(
                        "xi_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
                        + ("; Secure" if os.environ.get("VERCEL") else "")
                    ),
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

            if path == "/api/admin/student-permissions":
                if not self._require_admin():
                    return
                perms = ctx.db.save_student_permissions(body.get("permissions"))
                return self._send_json({"ok": True, "permissions": perms})

            if path.startswith("/api/admin/students/") and path.endswith("/delete"):
                if not self._require_admin():
                    return
                uid_text = path.strip("/").split("/")[-2]
                if not uid_text.isdigit():
                    return self._send_json({"ok": False, "error": "Invalid student ID."}, 400)
                ok, msg = ctx.db.delete_student_user(int(uid_text))
                if not ok:
                    return self._send_json({"ok": False, "error": msg}, 400)
                return self._send_json({"ok": True, "message": msg})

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
                if SupabaseStorage.is_reference(record["stored_path"]):
                    ctx.storage.delete(record["stored_path"])
                else:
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
                settings = load_settings(ctx.paths, ctx.db)
                for key in (
                    "auto_check_on_startup",
                    "daily_scrape_enabled",
                    "daily_scrape_interval_hours",
                    "tesseract_cmd",
                ):
                    if key in body:
                        settings[key] = body[key]
                save_settings(ctx.paths, settings, ctx.db)
                return self._send_json({"ok": True, "settings": settings})

            if path == "/api/sources":
                if not self._require_admin():
                    return
                if "sources" in body and isinstance(body["sources"], list):
                    cfg = load_sources(ctx.paths, ctx.db)
                    cfg["sources"] = body["sources"]
                    save_sources(ctx.paths, cfg, ctx.db)
                    return self._send_json({"ok": True, "sources": cfg})
                return self._send_json({"ok": False, "error": "Invalid sources payload"}, 400)

            if path == "/api/book/load-pdf":
                if not self._require_admin():
                    return
                pdf_path = str(body.get("pdf_path", "")).strip()
                extract_full = bool(body.get("extract_full", True))
                if not pdf_path or not Path(pdf_path).is_file():
                    return self._send_json({"ok": False, "error": "PDF file not found."}, 400)
                settings = load_settings(ctx.paths, ctx.db)
                settings["book_pdf_path"] = pdf_path
                save_settings(ctx.paths, settings, ctx.db)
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
                        settings = load_settings(ctx.paths, ctx.db)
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
                if os.environ.get("VERCEL"):
                    result = ctx.scheduler.run_now(trigger_type="manual")
                    return self._send_json(result, 200 if result.get("ok") else 503)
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
                        settings = load_settings(ctx.paths, ctx.db)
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

            if path == "/api/practice/upload-url":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "upload_pdf"):
                    return self._send_json({"ok": False, "error": "PDF upload is restricted by Admin."}, 403)
                if not ctx.paths.serverless:
                    return self._send_json({"ok": False, "error": "Direct upload is only used by the hosted version."}, 400)
                original_name = str(body.get("filename", "questions.pdf"))
                stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(original_name).stem).strip("_.") or "questions"
                key = f"practice-imports/{stem}-{secrets.token_hex(12)}.pdf"
                try:
                    upload_url, storage_ref = ctx.storage.create_signed_upload(key)
                    return self._send_json({"ok": True, "upload_url": upload_url, "storage_ref": storage_ref})
                except Exception as exc:
                    return self._send_json({"ok": False, "error": f"Could not prepare PDF upload: {exc}"}, 503)

            if path == "/api/practice/process-upload":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "upload_pdf"):
                    return self._send_json({"ok": False, "error": "PDF upload is restricted by Admin."}, 403)
                storage_ref = str(body.get("storage_ref", ""))
                filename = str(body.get("filename", "uploaded_questions.pdf"))
                if not SupabaseStorage.is_reference(storage_ref):
                    return self._send_json({"ok": False, "error": "Invalid uploaded PDF reference."}, 400)
                bucket, object_key = SupabaseStorage._parse_reference(storage_ref)
                if bucket != ctx.storage.bucket or not object_key.startswith("practice-imports/") or ".." in object_key.split("/"):
                    return self._send_json({"ok": False, "error": "Invalid uploaded PDF reference."}, 400)
                safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).stem).strip("_") or "uploaded_questions"
                temporary_workspace = tempfile.TemporaryDirectory(prefix="xi-practice-")
                dest = Path(temporary_workspace.name) / f"{safe_stem}-{secrets.token_hex(6)}.pdf"
                try:
                    pdf_bytes = ctx.storage.download(storage_ref)
                    if not pdf_bytes or len(pdf_bytes) > 80 * 1024 * 1024:
                        return self._send_json({"ok": False, "error": "PDF must be under 80 MB."}, 400)
                    dest.write_bytes(pdf_bytes)
                    settings = load_settings(ctx.paths, ctx.db)
                    result = import_pdf_into_practice_and_chapters(
                        db=ctx.db,
                        pdf_path=dest,
                        source_name=Path(filename).stem,
                        tesseract_cmd=str(settings.get("tesseract_cmd", "")),
                        force_best_chapter=True,
                    )
                    ctx.db.register_practice_pdf_import(
                        Path(filename).stem,
                        Path(filename).name,
                        storage_ref,
                        int(result.get("total_extracted", 0)),
                    )
                    return self._send_json({"ok": True, **result})
                except Exception as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 500)
                finally:
                    temporary_workspace.cleanup()

            if path == "/api/practice/generate-more":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "add_questions"):
                    return self._send_json({"ok": False, "error": "AI question generation is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                try:
                    chapter_number = int(body.get("chapter_number", 0))
                except (TypeError, ValueError):
                    chapter_number = 0
                topic_name = str(body.get("topic_name", "")).strip()
                category = str(body.get("category", "")).strip()
                if category.lower() == "all":
                    category = ""
                elif category:
                    category = category.title()
                question_type = str(body.get("question_type", "")).strip()
                if not chapter_number or question_type not in ("MCQ", "Short", "Long"):
                    return self._send_json({"ok": False, "error": "Select a chapter and question type (MCQ, Short, or Long)."}, 400)
                chapter = next((c for c in ctx.db.get_chapters() if int(c["chapter_number"]) == chapter_number), None)
                if not chapter:
                    return self._send_json({"ok": False, "error": "Select a valid chapter."}, 400)
                topic_tree = next(
                    (c for c in ctx.db.get_practice_topics_by_chapter() if int(c["chapter_number"]) == chapter_number),
                    None,
                )
                available_topics = [
                    t["topic_name"] for t in ((topic_tree or {}).get("topics") or [])
                ] or list(chapter.get("subtopics") or [])
                existing_in_ch = ctx.db.get_practice_questions(chapter_number=chapter_number)
                avoid_texts = [q["question_text"] for q in existing_in_ch]
                try:
                    questions = self._generate_ai_practice_questions(
                        chapter_number,
                        str(chapter["title"]),
                        topic_name,
                        question_type,
                        3,
                        category=category,
                        available_topics=available_topics,
                        existing_questions_to_avoid=avoid_texts,
                    )
                except RuntimeError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 503)
                return self._send_json({"ok": True, "questions": questions, "available_topics": available_topics})

            solution_match = re.fullmatch(r"/api/practice/questions/(\d+)/generate-solution", path)
            if solution_match:
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "practice", "add_questions"):
                    return self._send_json({"ok": False, "error": "AI solution generation is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                question = ctx.db.get_practice_question(int(solution_match.group(1)))
                if not question:
                    return self._send_json({"ok": False, "error": "Question not found."}, 404)
                current = str(question.get("answer_or_code") or "").strip()
                if current and not re.search(r"answer should|see textbook|refer to textbook|textbook notes", current, re.IGNORECASE):
                    return self._send_json({"ok": True, "answer_or_code": current, "saved": True})
                chapter = next((c for c in ctx.db.get_chapters() if int(c["chapter_number"]) == int(question["chapter_number"])), None)
                try:
                    generated = self._generate_ai_practice_questions(
                        int(question["chapter_number"]),
                        str(chapter["title"] if chapter else "Class XI Computer Science"),
                        str(question["topic_name"]),
                        str(question["question_type"]),
                        1,
                        existing_question=question,
                    )[0]
                except RuntimeError as exc:
                    return self._send_json({"ok": False, "error": str(exc)}, 503)
                answer = generated["answer_or_code"]
                if not ctx.db.update_practice_question_solution(int(question["id"]), answer):
                    return self._send_json({"ok": False, "error": "Could not save the generated solution."}, 500)
                return self._send_json({"ok": True, "answer_or_code": answer, "saved": True})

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
                ch_title = "Class XI Computer Science"
                for c in ctx.db.get_chapters():
                    if c["chapter_number"] == ch_num:
                        ch_id = c["id"]
                        ch_title = str(c.get("title") or ch_title)
                        break

                qtype = str(body.get("question_type", "Short")).strip()
                if qtype not in ("MCQ", "Short", "Long"):
                    qtype = "Short"
                cat = str(body.get("category", "Theory")).strip().title()
                if cat not in ("Theory", "Coding"):
                    cat = "Theory"
                opts = body.get("options", [])
                answer_or_code = str(body.get("answer_or_code", "")).strip()
                ai_warning = ""
                if (
                    not answer_or_code
                    or re.search(r"answer should|see textbook|refer to textbook|textbook notes", answer_or_code, re.IGNORECASE)
                ):
                    if os.environ.get("OPENAI_API_KEY", "").strip():
                        try:
                            generated = self._generate_ai_practice_questions(
                                ch_num,
                                ch_title,
                                topic_name,
                                qtype,
                                1,
                                category=cat,
                                existing_question={
                                    "question_text": qtext,
                                    "category": cat,
                                    "options": opts,
                                },
                            )[0]
                            answer_or_code = generated["answer_or_code"]
                        except RuntimeError as exc:
                            ai_warning = str(exc)

                marks = int(body.get("marks") or (1 if qtype == "MCQ" else 10 if qtype == "Long" else 3))
                h = hashlib.sha256(f"{ch_num}|{topic_name}|{qtext}".lower().encode("utf-8")).hexdigest()[:24]
                inserted = ctx.db.add_practice_question_if_unique(
                    {
                        "chapter_id": ch_id,
                        "chapter_number": ch_num,
                        "topic_name": topic_name,
                        "category": cat,
                        "question_type": qtype,
                        "marks": marks,
                        "question_text": qtext,
                        "options": opts,
                        "answer_or_code": answer_or_code,
                        "source_ref": "Teacher Added",
                        "normalized_hash": h,
                    }
                )
                return self._send_json(
                    {
                        "ok": inserted is not None,
                        "id": inserted,
                        "ai_generated": bool(answer_or_code and not str(body.get("answer_or_code", "")).strip()),
                        "ai_warning": ai_warning,
                    }
                )

            if path == "/api/test/generate":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_tab(perms, "test"):
                    return self._send_json({"ok": False, "error": "Make a Test is disabled for students."}, HTTPStatus.FORBIDDEN)
                try:
                    paper_count = int(body.get("paper_count", 1))
                except (TypeError, ValueError):
                    paper_count = 0
                if paper_count not in (1, 2, 3):
                    return self._send_json({"ok": False, "error": "Choose 1, 2, or 3 papers."}, 400)
                papers = self._build_test_set(body, paper_count)
                if papers is None:
                    return self._send_json(
                        {"ok": False, "error": "Please select at least one chapter or topic."}, 400
                    )
                if any(paper["total_marks"] != 75 for paper in papers):
                    return self._send_json({
                        "ok": False,
                        "error": "There are not enough different questions for full papers with this selection. Select more chapters or topics, or choose fewer papers.",
                    }, 400)
                ctx.last_generated_papers = papers
                ctx.last_test_sig = self._test_request_signature(body, paper_count)
                can_key = self._has_feature(perms, "test", "show_answer_key")
                rendered = [
                    {
                        "total_marks": paper["total_marks"],
                        "paper_html": render_test_preview_html(paper, include_key=False),
                        "key_html": render_test_preview_html(paper, include_key=True) if can_key else "",
                    }
                    for paper in papers
                ]
                first = rendered[0]
                return self._send_json(
                    {
                        "ok": True,
                        "total_marks": first["total_marks"],
                        "paper_html": first["paper_html"],
                        "key_html": first["key_html"],
                        "papers": rendered,
                        "can_view_key": can_key,
                    }
                )

            if path == "/api/export/model-solutions":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                if not self._has_feature(perms, "model_solutions", "download_pdf"):
                    return self._send_json({"ok": False, "error": "Model Paper Solutions PDF download is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                try:
                    ch_filter = int(body.get("chapter_number") or 0)
                except (TypeError, ValueError):
                    ch_filter = 0
                questions = self._get_model_paper_solutions()
                if ch_filter > 0:
                    questions = [q for q in questions if int(q.get("chapter_number") or 0) == ch_filter]
                if not questions:
                    return self._send_json({"ok": False, "error": "No model-paper solutions are available to export."}, 404)
                prefix = f"Model_Paper_Solutions_Ch{ch_filter}" if ch_filter > 0 else "Model_Paper_Solutions"
                return self._export_file_response(
                    fmt="pdf",
                    prefix=prefix,
                    docx_fn=lambda p: None,
                    pdf_fn=lambda p: export_model_paper_solutions_to_pdf(questions, p),
                    as_link=bool(body.get("as_link", False)),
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
                try:
                    paper_count = int(body.get("paper_count", 1))
                    paper_index = int(body.get("paper_index", 0))
                except (TypeError, ValueError):
                    return self._send_json({"ok": False, "error": "Invalid paper selection."}, 400)
                if paper_count not in (1, 2, 3) or paper_index < 0 or paper_index >= paper_count:
                    return self._send_json({"ok": False, "error": "Invalid paper selection."}, 400)
                sig = self._test_request_signature(body, paper_count)
                if ctx.last_generated_papers and ctx.last_test_sig == sig:
                    papers = ctx.last_generated_papers
                else:
                    papers = self._build_test_set(body, paper_count) or []
                    ctx.last_generated_papers = papers
                    ctx.last_test_sig = sig
                if len(papers) != paper_count or paper_index >= len(papers):
                    return self._send_json({"ok": False, "error": "Select at least one chapter or topic first."}, 400)
                if any(item["total_marks"] != 75 for item in papers):
                    return self._send_json({
                        "ok": False,
                        "error": "There are not enough different questions for full papers with this selection. Select more chapters or topics, or choose fewer papers.",
                    }, 400)
                paper = papers[paper_index]
                can_key = self._has_feature(perms, "test", "show_answer_key")
                return self._export_file_response(
                    fmt=fmt,
                    prefix=f"Class_XI_CS_Paper_{paper_index + 1:02d}",
                    docx_fn=lambda p: export_test_to_docx(paper, p, include_key=can_key),
                    pdf_fn=lambda p: export_test_to_pdf(paper, p),
                    as_link=as_link,
                )

            if path == "/api/export/chapter":
                sess = self._require_auth()
                if not sess:
                    return
                perms = self._student_perms(sess)
                fmt = str(body.get("format", "docx")).lower()
                if fmt == "pdf":
                    if not self._has_feature(perms, "chapters", "export_pdf"):
                        return self._send_json({"ok": False, "error": "Chapter PDF export is disabled by Admin."}, HTTPStatus.FORBIDDEN)
                elif sess["role"] != "admin":
                    return self._send_json({"ok": False, "error": "Students can export chapter questions as PDF only."}, HTTPStatus.FORBIDDEN)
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

        def _generate_ai_practice_questions(
            self,
            chapter_number: int,
            chapter_title: str,
            topic_name: str,
            question_type: str,
            count: int,
            category: str = "",
            existing_question: Optional[Dict[str, Any]] = None,
            available_topics: Optional[List[str]] = None,
            existing_questions_to_avoid: Optional[List[str]] = None,
        ) -> List[Dict[str, Any]]:
            api_key = os.environ.get("OPENAI_API_KEY", "").strip()
            if not api_key:
                raise RuntimeError(
                    "AI generation is not configured. Add OPENAI_API_KEY to your .env "
                    "and host environment variables, then restart the app."
                )
            base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
            model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
            marks = 1 if question_type == "MCQ" else (10 if question_type == "Long" else 3)
            requested_cat = str(category or "").strip().title()
            if requested_cat not in ("Theory", "Coding"):
                requested_cat = ""
            topics_pool = list(available_topics or ([] if not topic_name else [topic_name]))
            prompt = build_ai_criteria_prompt(
                chapter_number=chapter_number,
                chapter_title=chapter_title,
                topic_name=topic_name,
                question_type=question_type,
                category=requested_cat,
                count=count,
                existing_question=existing_question,
                available_topics=topics_pool,
                existing_questions_to_avoid=existing_questions_to_avoid,
            )
            system_prompt = (
                "You are an expert Class XI Computer Science teacher (Sindh Textbook Board / BIEK 2027). "
                "Follow every rule inside question_type_criteria, coding_constraints, and global_formatting_rules strictly. "
                "Return only a valid JSON object matching response_schema. "
                "For all Python programs use simple beginner if/elif/else and basic loops — NEVER use built-in shortcuts "
                "like max(), min(), sum(), len(), sorted(), enumerate(), all(), or dict.get(). "
                "For any 10-mark Long descriptive/coding question, ALWAYS write detailed theory headings first (5+ headings, 3-4 sentences each) AND then Python code."
            )
            try:
                response = requests.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.5,
                        "max_tokens": 6000 if question_type == "Long" else 3500,
                    },
                    timeout=90,
                )
            except requests.RequestException as exc:
                raise RuntimeError("Could not reach the AI service. Check the server's internet connection and try again.") from exc
            if response.status_code == 401:
                raise RuntimeError("The AI service rejected OPENAI_API_KEY. Check the server environment variable.")
            if response.status_code == 429:
                raise RuntimeError("The AI service is rate-limited or out of quota. Try again later.")
            if response.status_code >= 400:
                raise RuntimeError(f"The AI service returned an error (HTTP {response.status_code}). Check the AI model and account settings.")
            try:
                result = response.json()
                content = result["choices"][0]["message"]["content"]
                if isinstance(content, list):
                    content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
                parsed = json.loads(str(content))
                generated_rows = parsed.get("questions") if isinstance(parsed, dict) else None
            except (ValueError, KeyError, IndexError, TypeError):
                raise RuntimeError("The AI returned an unreadable response. Please generate again.")
            if not isinstance(generated_rows, list) or len(generated_rows) != count:
                raise RuntimeError("The AI did not return the requested number of questions. Please generate again.")

            validated: List[Dict[str, Any]] = []
            seen_questions = set()
            for index, item in enumerate(generated_rows):
                if not isinstance(item, dict):
                    raise RuntimeError("The AI returned an invalid question. Please generate again.")
                question_text = str(existing_question["question_text"] if existing_question else item.get("question_text", "")).strip()
                if not question_text:
                    raise RuntimeError("The AI returned a question without question text. Please generate again.")
                normalized_question = re.sub(r"[^a-z0-9]+", " ", question_text.lower()).strip()
                if normalized_question in seen_questions:
                    raise RuntimeError("The AI returned duplicate questions. Please generate again.")
                seen_questions.add(normalized_question)

                if existing_question:
                    item_cat = str(existing_question.get("category") or requested_cat or "").strip().title()
                elif requested_cat:
                    item_cat = requested_cat
                else:
                    item_cat = str(item.get("category", "") or "").strip().title()
                if item_cat not in ("Theory", "Coding"):
                    item_cat = "Coding" if re.search(r"\b(program|python|code|loop|if statement)\b", question_text, re.IGNORECASE) else "Theory"

                resolved_topic = topic_name
                if not resolved_topic:
                    cand_topic = str(item.get("topic_name") or "").strip()
                    if cand_topic in topics_pool:
                        resolved_topic = cand_topic
                    elif topics_pool:
                        resolved_topic = _pick_best_topic(question_text, topics_pool, chapter_number)
                    else:
                        resolved_topic = f"Unit {chapter_number} Practice"

                options = existing_question.get("options", []) if existing_question else item.get("options", [])
                if question_type == "MCQ":
                    if not isinstance(options, list) or len(options) != 4 or len({str(option).strip().casefold() for option in options}) != 4:
                        raise RuntimeError("The AI did not return four distinct MCQ choices. Please generate again.")
                else:
                    options = []

                solution = validate_and_normalize_ai_solution(
                    question_type=question_type,
                    question_text=question_text,
                    category=item_cat,
                    raw_solution=str(item.get("solution", "")).strip(),
                    options=[str(o).strip() for o in options],
                    correct_option=str(item.get("correct_option", "")).strip(),
                )
                validated.append({
                    "question_type": question_type,
                    "category": item_cat,
                    "topic_name": resolved_topic,
                    "marks": marks,
                    "question_text": question_text,
                    "options": [str(option).strip() for option in options],
                    "answer_or_code": solution,
                })
            return validated

        def _model_mcq_solution(self, answer: str, options: List[str]) -> str:
            raw = (answer or "").strip()
            key_match = re.match(r"^\s*\(?([a-d])\)?\s*[).:\-]?\s*(.*)$", raw, re.IGNORECASE)
            if options and key_match:
                choice_index = ord(key_match.group(1).lower()) - ord("a")
                if 0 <= choice_index < len(options):
                    return f"({key_match.group(1).lower()}) {options[choice_index]}"
            if options:
                normalized = re.sub(r"[^a-z0-9]+", " ", raw.lower()).strip()
                for index, option in enumerate(options):
                    opt_norm = re.sub(r"[^a-z0-9]+", " ", option.lower()).strip()
                    if normalized and (normalized == opt_norm or opt_norm in normalized):
                        return f"({chr(97 + index)}) {option}"
            return raw.splitlines()[0] if raw else ""

        @staticmethod
        def _clean_solution_headers(raw: str) -> str:
            """Remove duplicate wrapper headings (e.g. repeated ### Answer) safely."""
            cleaned = (raw or "").strip()
            cleaned = re.sub(r"(?:#{1,3}\s*(?:Answer|Solution)\b[:\s]*){2,}", "### Answer\n\n", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"```\s*(?:pyhton|py|python)\b", "```python", cleaned, flags=re.IGNORECASE)
            return cleaned.strip()

        def _model_short_solution(self, question: str, answer: str) -> str:
            raw = self._clean_solution_headers(answer)
            if not raw:
                return ""
            raw = re.sub(r"\|\s+\|", "|\n|", raw)
            lower_q = question.lower()

            # Preserve well-structured curated solutions (with headings, fenced code,
            # diagrams, or proper Markdown comparison tables) without stripping prose.
            if re.search(r"(?m)^#{1,3}\s+", raw):
                # Guard against corrupted tables whose row 0 duplicated the last row
                lines = raw.splitlines()
                table_indices = [i for i, ln in enumerate(lines) if ln.strip().startswith("|") and ln.strip().endswith("|")]
                if len(table_indices) >= 3:
                    first_row = lines[table_indices[0]].strip()
                    last_row = lines[table_indices[-1]].strip()
                    if first_row == last_row:
                        lines[table_indices[0]] = "| Feature | First Item | Second Item |"
                        raw = "\n".join(lines)
                return raw

            keep_visual = any(cue in lower_q for cue in ("truth table", "logic diagram", "gate diagram", "draw nand", "draw logic circuit", "draw the symbol", "k-map"))
            if keep_visual or "```" in raw or "[Diagram:" in raw:
                return f"### Answer\n\n{raw}"

            if re.search(r"\b(program|write code|python code)\b", lower_q) and re.search(r"(?m)^\s*(?:#\s*\d|(?:if|elif|else|for|while)\b|[A-Za-z_]\w*\s*=|\s*(?:print|input)\s*\()", raw):
                return f"### Program\n\n```python\n{raw}\n```"

            table_lines = [line.strip() for line in raw.splitlines() if line.strip().startswith("|") and line.strip().endswith("|")]
            if table_lines:
                parsed = [[cell.strip() for cell in line.strip("|").split("|")] for line in table_lines]
                parsed = [row for row in parsed if not row or not all(re.fullmatch(r":?-{2,}:?", cell) for cell in row if cell)]
                if parsed and len(parsed) > 1:
                    normalized_rows = [[re.sub(r"[*`_]", "", cell).strip() for cell in row] for row in parsed]
                    if len(normalized_rows[0]) == 3 and (not normalized_rows[0][0] or normalized_rows[0][0].lower() in ("aspect", "feature", "basis", "criteria")):
                        normalized_rows[0][0] = "Feature"
                    width = max(len(row) for row in normalized_rows)
                    normalized_rows = [row + [""] * (width - len(row)) for row in normalized_rows]
                    table = ["| " + " | ".join(row) + " |", "| " + " | ".join(["---"] * width) + " |"]
                    table.extend("| " + " | ".join(row) + " |" for row in normalized_rows[1:])
                    return "### Comparison\n\n" + "\n".join(table)

            entries = re.split(r"(?m)(?=^\s*\d+[.)]\s+)", raw)
            points: List[str] = []
            if len(entries) > 1:
                for entry in entries:
                    piece = re.sub(r"^\s*\d+[.)]\s*", "", entry.strip())
                    piece = re.sub(r"\s+", " ", piece)
                    piece = re.sub(r"\*\*(.*?)\*\*", r"\1", piece)
                    piece = piece.strip(" /\n")
                    if piece:
                        points.append(piece)
            if points:
                paragraph = " ".join(points[:5])
                return f"### Answer\n\n{paragraph}"

            paragraph = re.sub(r"\s+", " ", raw).strip()
            return f"### Answer\n\n{paragraph}"

        def _model_long_solution(self, question: str, answer: str) -> str:
            """Normalize long model-paper answers into readable rich content without dropping prose."""
            raw = self._clean_solution_headers(answer)
            if not raw:
                return ""
            raw = re.sub(r"\\\\\s*(?:\r?\n)", "\n", raw)

            # If already structured with Markdown headings, preserve all headings,
            # tables, 3D diagrams, explanations, and code fences intact.
            if re.search(r"(?m)^#{1,3}\s+", raw):
                return raw

            fence = re.search(r"(?ms)^\s*```[^\n]*\n(.*?)\n?\s*```\s*$", raw)
            if fence:
                code_candidate = re.sub(r"(?m)\\\s*$", "", fence.group(1)).strip()
                return f"### Program\n\n```python\n{code_candidate}\n```"

            code_like = (
                re.search(r"\b(program|python code|write code|write a program)\b", question, re.I)
                and re.search(r"(?m)^\s*(?:if\b|elif\b|else\b|for\b|while\b|[A-Za-z_]\w*\s*=|print\s*\()", raw)
            )
            if code_like and not re.search(r"(?m)^###", raw):
                code_candidate = re.sub(r"(?m)\\\s*$", "", raw).strip()
                return f"### Program\n\n```python\n{code_candidate}\n```"

            paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
            return "### Answer\n\n" + "\n\n".join(paragraphs)

        @staticmethod
        def _official_model_paper_order_key(qtype: str, qtext: str) -> Tuple[int, int, str]:
            """Order Model Paper questions to match the official BIEK 2027 Model Paper PDF."""
            norm = re.sub(r"[^a-z0-9]+", " ", (qtext or "").lower()).strip()
            ordered_prefixes: Dict[str, List[str]] = {
                "MCQ": [
                    "a digital signal has",
                    "this osi layer is responsible for routing",
                    "a primary source of information is",
                    "this tool shows all possible input",
                    "this is the first phase of sdlc",
                    "this gate is also called an inverter",
                    "this is the correct statement to insert comments",
                    "this is the process of arranging a collection",
                    "standard indentation in python",
                    "this object is used to retrieve data",
                    "step by step logical procedure used to solve",
                    "binary search directly requires the search list",
                    "this is a dbms",
                    "copying work of someone else without giving credit",
                    "this assistive technology converts on screen text",
                ],
                "Short": [
                    "what is discrete and continuous quantity",
                    "write a program in python that print",
                    "how many types of error occurred in python",
                    "write a program that compute and print the area",
                    "draw nand gate diagram with truth table",
                    "what is algorithm write two types",
                    "draw logic circuit of y",
                    "why we use digital system",
                    "write a program in python to print greater number",
                    "compare waterfall and agile",
                    "simplify 3 var",
                    "what is the difference between for loop and a while loop",
                    "what do you mean by decomposition",
                    "define artificial intelligence",
                    "what is the difference between sensor and actuator",
                ],
                "Long": [
                    "explain any five logic gates",
                    "describe any two searching algorithm",
                    "explain software development life cycle",
                    "explain python data types",
                    "explain database relationship",
                    "write a note on different bitwise operators",
                ],
            }
            type_order = {"MCQ": 0, "Short": 1, "Long": 2}
            t_rank = type_order.get(qtype, 9)
            candidates = ordered_prefixes.get(qtype, [])
            for idx, prefix in enumerate(candidates):
                if prefix in norm:
                    return (t_rank, idx, norm)
            return (t_rank, 999, norm)

        def _get_model_paper_solutions(self) -> List[Dict[str, Any]]:
            all_practice = ctx.db.get_practice_questions()
            official_rows = [
                q for q in all_practice
                if str(q.get("source_ref") or "").strip().lower() == "biek 2027 model paper"
            ]
            unique: Dict[str, Dict[str, Any]] = {}

            def add_question(question: Dict[str, Any], source: str) -> None:
                qtype = str(question.get("question_type") or "").strip()
                qtext = str(question.get("question_text") or "").strip()
                raw_answer = str(question.get("answer_or_code") or question.get("answer_text") or "").strip()
                if qtype not in ("MCQ", "Short", "Long") or not qtext or not raw_answer:
                    return
                if re.search(r"answer should|see textbook|refer to textbook|solution included in textbook", raw_answer, re.IGNORECASE):
                    return
                key = re.sub(r"[^a-z0-9]+", " ", qtext.lower()).strip()
                options = question.get("options") or []
                if qtype == "MCQ":
                    solution = self._model_mcq_solution(raw_answer, options)
                elif qtype == "Short":
                    solution = self._model_short_solution(qtext, raw_answer)
                else:
                    solution = self._model_long_solution(qtext, raw_answer)
                if not solution:
                    return
                row = {
                    "id": question.get("id"),
                    "question_type": qtype,
                    "question_text": qtext,
                    "options": options,
                    "answer_text": solution,
                    "topic_name": question.get("topic_name") or "Model Paper",
                    "chapter_number": question.get("chapter_number") or 0,
                    "marks": int(question.get("marks") or (1 if qtype == "MCQ" else 10 if qtype == "Long" else 3)),
                    "source_ref": source,
                }
                if key not in unique or source == "BIEK 2027 Model Paper":
                    unique[key] = row

            if official_rows:
                for question in official_rows:
                    add_question(question, str(question.get("source_ref") or "BIEK 2027 Model Paper"))
            else:
                for question in all_practice:
                    source = str(question.get("source_ref") or "")
                    if "model paper" in source.lower():
                        add_question(question, source)
                for question in ctx.db.get_questions(source_type="biek_paper"):
                    paper_name = str(question.get("paper_name") or "")
                    if "model paper" in paper_name.lower():
                        add_question(question, paper_name)

            return sorted(
                unique.values(),
                key=lambda q: self._official_model_paper_order_key(q["question_type"], q["question_text"]),
            )

        def _test_request_signature(self, body: Dict[str, Any], paper_count: int) -> str:
            raw_sources = body.get("sources")
            norm_sources = sorted(
                {str(s).strip().lower() for s in raw_sources if str(s).strip()}
                if isinstance(raw_sources, list) and raw_sources
                else {"exercise", "practice", "model_paper"}
            )
            return json.dumps(
                {
                    "topics": body.get("topics") or [],
                    "chapter_numbers": body.get("chapter_numbers") or [],
                    "sources": norm_sources,
                    "title": body.get("title", ""),
                    "institute": body.get("institute", ""),
                    "teacher_name": body.get("teacher_name", ""),
                    "shuffle": bool(body.get("shuffle", True)),
                    "paper_count": paper_count,
                },
                sort_keys=True,
            )

        def _build_test_set(self, body: Dict[str, Any], paper_count: int) -> Optional[List[Dict[str, Any]]]:
            papers: List[Dict[str, Any]] = []
            excluded: List[str] = []
            for _ in range(paper_count):
                paper = self._build_test_from_topics(body, excluded_questions=excluded)
                if paper is None:
                    return None
                papers.append(paper)
                excluded.extend(self._questions_in_test_paper(paper))
            return papers

        def _questions_in_test_paper(self, paper: Dict[str, Any]) -> List[str]:
            questions: List[str] = [q["question_text"] for q in paper.get("mcqs", [])]
            for item in paper.get("short_parts", []):
                questions.append(item["main"]["question_text"])
                if item.get("or_alt"):
                    questions.append(item["or_alt"]["question_text"])
            for item in paper.get("long_items", []):
                questions.append(item["main"]["question_text"])
                if item.get("or_alt"):
                    questions.append(item["or_alt"]["question_text"])
            return questions

        def _build_test_from_topics(
            self, body: Dict[str, Any], excluded_questions: Optional[List[str]] = None
        ) -> Optional[Dict[str, Any]]:
            """
            Select questions matching the user's chosen Chapters & Topics evenly from
            Textbook Exercises, Practise Questions, and Model Paper, then build a paper
            following the exact BIEK Model Paper 2027 Onwards format (60 Subjective + 15 MCQ).
            """
            selected_topics = body.get("topics") or []
            selected_ch_nums = {
                int(c) for c in (body.get("chapter_numbers") or []) if str(c).isdigit()
            }
            raw_sources = body.get("sources")
            allowed_sources = (
                {str(s).strip().lower() for s in raw_sources if str(s).strip()}
                if isinstance(raw_sources, list) and raw_sources
                else {"exercise", "practice", "model_paper"}
            )
            # Practise Questions unifies Exercises + BIEK 2027 Caliber + Model Paper without duplicates,
            # so selecting "Practise" pulls across all sources cleanly (with concept dedup enforced).
            if "practice" in allowed_sources:
                allowed_sources = allowed_sources | {"exercise", "model_paper"}

            all_practice = ctx.db.get_practice_questions()
            all_bank = ctx.db.get_questions()
            candidates_by_key: Dict[str, Dict[str, Any]] = {}

            def classify_practice_source(source_ref: str) -> str:
                low = (source_ref or "").strip().lower()
                if "model paper" in low:
                    return "model_paper"
                if "textbook exercise" in low or "book exercise" in low:
                    return "exercise"
                return "practice"

            def classify_bank_source(source_type: str, paper_name: str) -> str:
                low_p = (paper_name or "").strip().lower()
                if source_type == "book_exercise" or "book exercise" in low_p:
                    return "exercise"
                if "model paper" in low_p:
                    return "model_paper"
                return "practice"

            source_priority = {"model_paper": 3, "exercise": 2, "practice": 1}

            def register_candidate(row: Dict[str, Any]) -> None:
                if row["question_source"] not in allowed_sources:
                    return
                key = re.sub(r"\s+", " ", row["question_text"].strip().casefold())
                if not key:
                    return
                existing = candidates_by_key.get(key)
                if not existing:
                    candidates_by_key[key] = row
                    return
                new_prio = source_priority.get(row["question_source"], 0)
                old_prio = source_priority.get(existing["question_source"], 0)
                if new_prio > old_prio or (
                    new_prio == old_prio and len(row.get("answer_text") or "") > len(existing.get("answer_text") or "")
                ):
                    candidates_by_key[key] = row

            for p in all_practice:
                q_src = classify_practice_source(str(p.get("source_ref") or ""))
                register_candidate(
                    {
                        "question_type": p["question_type"],
                        "question_text": p["question_text"],
                        "options": p.get("options", []),
                        "answer_text": p.get("answer_or_code", ""),
                        "chapter_number": p["chapter_number"],
                        "topic_name": p["topic_name"],
                        "question_source": q_src,
                    }
                )
            for q in all_bank:
                q_src = classify_bank_source(str(q.get("source_type") or ""), str(q.get("paper_name") or ""))
                register_candidate(
                    {
                        "question_type": q["question_type"],
                        "question_text": q["question_text"],
                        "options": q.get("options", []),
                        "answer_text": q.get("answer_text", ""),
                        "chapter_number": q.get("chapter_number") or 0,
                        "topic_name": q.get("topic_name", ""),
                        "question_source": q_src,
                    }
                )

            combined_fallback = list(candidates_by_key.values())

            excluded_list = [str(text).strip() for text in (excluded_questions or []) if str(text).strip()]
            if excluded_list:
                excluded_exact = {re.sub(r"\s+", " ", t.casefold()) for t in excluded_list}
                combined_fallback = [
                    q
                    for q in combined_fallback
                    if re.sub(r"\s+", " ", q["question_text"].strip().casefold()) not in excluded_exact
                    and not any(are_same_concept_questions(q["question_text"], ex) for ex in excluded_list)
                ]

            if not combined_fallback:
                return None

            topic_pairs = {
                (int(t["chapter_number"]), str(t["topic_name"]))
                for t in selected_topics
                if "chapter_number" in t and "topic_name" in t
            }
            # Include umbrella Chapter 3 Exercise topic when any Chapter 3 selection/loop topic is picked
            if any(
                ch == 3 and ("conditional" in tname.lower() or "control" in tname.lower() or "loop" in tname.lower())
                for ch, tname in topic_pairs
            ):
                topic_pairs.add((3, "Control Structures (Selection & Loops)"))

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
                excluded_questions=excluded_list,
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
                if as_link and (ctx.paths.serverless or (getattr(ctx.paths, "cloud_only", False) and ctx.storage.enabled)):
                    with tempfile.TemporaryDirectory() as tmp:
                        out_file = Path(tmp) / f"{prefix}.{ext}"
                        if ext == "pdf":
                            pdf_fn(out_file)
                        else:
                            docx_fn(out_file)
                        key = f"exports/{prefix}_{secrets.token_hex(12)}.{ext}"
                        reference = ctx.storage.upload(key, out_file.read_bytes(), mime)
                        signed_url = ctx.storage.create_signed_download(reference)
                        sep = "&" if "?" in signed_url else "?"
                        download_url = f"{signed_url}{sep}download={urllib.parse.quote(out_file.name)}"
                        return self._send_json(
                            {
                                "ok": True,
                                "url": download_url,
                                "filename": out_file.name,
                                "size": out_file.stat().st_size,
                            }
                        )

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
    ctx = create_app_context(paths, db)
    actual_port = pick_free_port(port)
    server = ThreadingHTTPServer(("0.0.0.0", actual_port), make_handler(ctx))
    return server, actual_port, ctx


def create_app_context(
    paths: AppPaths,
    db: Database,
    *,
    initialize_local_data: bool = True,
) -> AppContext:
    """Build app services independently from the local HTTP server lifecycle.

    Serverless adapters can construct the same request context without rerunning
    local PDF discovery and data seeding for every cold start.
    """
    scheduler = DailyScraperScheduler(paths, db)
    ctx = AppContext(paths, db, scheduler)
    if initialize_local_data:
        ctx.initialize_local_data()
    return ctx
