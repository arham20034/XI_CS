"""
database.py
Thread-safe SQLite storage layer for chapters, sub-topics, SLOs, teacher notes, bookmarks,
scraped BIEK items, manual label overrides, questions, practice questions (by chapter/topic
with Theory vs Coding), and daily scrape logs.
"""

from __future__ import annotations

import json
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from auth_manager import (
    hash_password,
    hash_session_token,
    sanitize_student_permissions,
    verify_password,
)

from question_parser import (
    are_same_concept_questions,
    compute_question_hash,
    question_matches_search,
)


def _postgres_placeholders(sql: str) -> str:
    """Translate SQLite's ? parameters without changing quoted string literals."""
    output: List[str] = []
    quote = ""
    i = 0
    while i < len(sql):
        char = sql[i]
        if quote:
            output.append(char)
            if char == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    output.append(sql[i + 1])
                    i += 1
                else:
                    quote = ""
        elif char in ("'", '"'):
            quote = char
            output.append(char)
        elif char == "?":
            output.append("%s")
        else:
            output.append(char)
        i += 1
    return "".join(output)


class _PostgresCursor:
    def __init__(self, connection: "_PostgresConnection", cursor: Any) -> None:
        self.connection = connection
        self.cursor = cursor

    def execute(self, sql: str, params: tuple = ()) -> "_PostgresCursor":
        sql = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "BIGSERIAL PRIMARY KEY", sql, flags=re.I)
        sql = re.sub(r"\bINTEGER\b", "BIGINT", sql, flags=re.I)
        sql = _postgres_placeholders(sql)
        if sql.lstrip().upper().startswith("PRAGMA "):
            return self
        try:
            self.cursor.execute(sql, params)
        except self.connection.psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc
        return self

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def fetchone(self) -> Any:
        return self.cursor.fetchone()

    def fetchall(self) -> Any:
        return self.cursor.fetchall()

    def __iter__(self):
        return iter(self.cursor)

    @property
    def rowcount(self) -> int:
        return self.cursor.rowcount

    @property
    def lastrowid(self) -> int:
        row = self.connection.execute("SELECT LASTVAL() AS id").fetchone()
        return int(row["id"])


class _PostgresConnection:
    def __init__(self, dsn: str) -> None:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("Install psycopg[binary] to use Supabase Postgres.") from exc
        self.psycopg = psycopg
        self.raw = psycopg.connect(dsn, row_factory=dict_row, autocommit=False)

    def execute(self, sql: str, params: tuple = ()) -> _PostgresCursor:
        return _PostgresCursor(self, self.raw.cursor()).execute(sql, params)

    def cursor(self) -> _PostgresCursor:
        return _PostgresCursor(self, self.raw.cursor())

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Thread-safe SQLite or Supabase Postgres storage layer."""

    def __init__(self, db_path: Path, *, seed_users: bool = True) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._seed_users = seed_users
        database_url = os.environ.get("SUPABASE_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
        self._is_postgres = bool(database_url)
        if os.environ.get("VERCEL") and not database_url:
            raise RuntimeError("Set SUPABASE_DATABASE_URL in Vercel before deploying the application API.")
        if self._is_postgres:
            self._conn = _PostgresConnection(database_url)
        else:
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0,
            )
            self._conn.row_factory = sqlite3.Row
        self._init_schema()

    @property
    def is_postgres(self) -> bool:
        return self._is_postgres

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS chapters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chapter_number INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    page_range TEXT DEFAULT '',
                    pdf_start_page INTEGER DEFAULT 0,
                    pdf_end_page INTEGER DEFAULT 0,
                    summary TEXT DEFAULT '',
                    key_points_json TEXT DEFAULT '[]',
                    slos_json TEXT DEFAULT '[]',
                    subtopics_json TEXT DEFAULT '[]',
                    keywords_json TEXT DEFAULT '[]',
                    raw_text TEXT DEFAULT '',
                    ocr_completed INTEGER DEFAULT 0,
                    notes TEXT DEFAULT '',
                    is_bookmarked INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS biek_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    source_id TEXT DEFAULT 'biek_official',
                    source_name TEXT DEFAULT '',
                    category TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    auto_label TEXT NOT NULL DEFAULT 'UNSURE',
                    manual_label TEXT DEFAULT NULL,
                    label_reason TEXT DEFAULT '',
                    detected_year TEXT DEFAULT '',
                    is_new INTEGER NOT NULL DEFAULT 1,
                    is_downloaded INTEGER NOT NULL DEFAULT 0,
                    local_path TEXT DEFAULT '',
                    parsed_questions_count INTEGER DEFAULT 0,
                    first_seen_at TEXT NOT NULL,
                    last_checked_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS label_overrides (
                    item_key TEXT PRIMARY KEY,
                    manual_label TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dismissed_biek_urls (
                    url TEXT PRIMARY KEY,
                    dismissed_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chapter_id INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
                    question_type TEXT NOT NULL,
                    category TEXT DEFAULT 'Theory',
                    topic_name TEXT DEFAULT '',
                    question_text TEXT NOT NULL,
                    options_json TEXT DEFAULT '[]',
                    answer_text TEXT DEFAULT '',
                    source_type TEXT NOT NULL,
                    paper_name TEXT DEFAULT '',
                    year TEXT DEFAULT '',
                    source_url TEXT DEFAULT '',
                    normalized_hash TEXT NOT NULL,
                    is_new INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS practice_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chapter_id INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
                    chapter_number INTEGER NOT NULL DEFAULT 0,
                    topic_name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Theory',
                    question_type TEXT NOT NULL DEFAULT 'Short',
                    marks INTEGER NOT NULL DEFAULT 3,
                    question_text TEXT NOT NULL,
                    options_json TEXT DEFAULT '[]',
                    answer_or_code TEXT DEFAULT '',
                    source_ref TEXT DEFAULT 'BIEK 2027 Caliber',
                    normalized_hash TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS practice_pdf_imports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_ref TEXT NOT NULL UNIQUE,
                    original_name TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    question_count INTEGER NOT NULL DEFAULT 0,
                    imported_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scrape_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_at TEXT NOT NULL,
                    trigger_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    items_found INTEGER DEFAULT 0,
                    new_items INTEGER DEFAULT 0,
                    questions_added INTEGER DEFAULT 0,
                    message TEXT DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_questions_chapter ON questions(chapter_id);
                CREATE INDEX IF NOT EXISTS idx_questions_hash ON questions(normalized_hash);
                CREATE INDEX IF NOT EXISTS idx_questions_type ON questions(question_type);
                CREATE INDEX IF NOT EXISTS idx_practice_ch_topic ON practice_questions(chapter_number, topic_name);

                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    role TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    center_name TEXT DEFAULT '',
                    security_code_hash TEXT DEFAULT '',
                    mfa_secret TEXT DEFAULT '',
                    mfa_pending_secret TEXT DEFAULT '',
                    mfa_enabled INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    username TEXT NOT NULL,
                    role TEXT NOT NULL,
                    mfa_verified_until TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mfa_challenges (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at DOUBLE PRECISION NOT NULL
                );

                CREATE TABLE IF NOT EXISTS student_announcements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    biek_item_id INTEGER UNIQUE,
                    title TEXT NOT NULL,
                    category TEXT DEFAULT 'Announcement',
                    summary TEXT DEFAULT '',
                    source_name TEXT DEFAULT 'BIEK Official',
                    url TEXT DEFAULT '',
                    detected_year TEXT DEFAULT '',
                    published_at TEXT NOT NULL
                );
                """
            )
            # Safe migration for existing databases created before category/topic_name columns
            if self._is_postgres:
                cols = {
                    r["column_name"]
                    for r in cur.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = 'questions'"
                    ).fetchall()
                }
            else:
                cols = {
                    r["name"]
                    for r in cur.execute("PRAGMA table_info(questions)").fetchall()
                }
            if "category" not in cols:
                cur.execute(
                    "ALTER TABLE questions ADD COLUMN "
                    + ("IF NOT EXISTS " if self._is_postgres else "")
                    + "category TEXT DEFAULT 'Theory'"
                )
            if "topic_name" not in cols:
                cur.execute(
                    "ALTER TABLE questions ADD COLUMN "
                    + ("IF NOT EXISTS " if self._is_postgres else "")
                    + "topic_name TEXT DEFAULT ''"
                )
            if self._is_postgres:
                user_cols = {
                    r["column_name"]
                    for r in cur.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = 'users'"
                    ).fetchall()
                }
            else:
                user_cols = {
                    r["name"]
                    for r in cur.execute("PRAGMA table_info(users)").fetchall()
                }
            if "center_name" not in user_cols:
                cur.execute(
                    "ALTER TABLE users ADD COLUMN "
                    + ("IF NOT EXISTS " if self._is_postgres else "")
                    + "center_name TEXT DEFAULT ''"
                )
            if "security_code_hash" not in user_cols:
                cur.execute(
                    "ALTER TABLE users ADD COLUMN "
                    + ("IF NOT EXISTS " if self._is_postgres else "")
                    + "security_code_hash TEXT DEFAULT ''"
                )
            if self._is_postgres:
                expiry_col = cur.execute(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'mfa_challenges' "
                    "AND column_name = 'expires_at'"
                ).fetchone()
                if expiry_col and expiry_col["data_type"] == "real":
                    cur.execute(
                        "ALTER TABLE mfa_challenges ALTER COLUMN expires_at "
                        "TYPE DOUBLE PRECISION USING expires_at::DOUBLE PRECISION"
                    )
            cur.execute(
                "DELETE FROM scrape_logs WHERE id NOT IN "
                "(SELECT id FROM scrape_logs ORDER BY id DESC LIMIT 1)"
            )
            self._conn.commit()
        if self._seed_users:
            self.ensure_default_users()

    # ------------------------------------------------------------------
    # App state & Scrape Logs
    # ------------------------------------------------------------------
    def get_state(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM app_state WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else default

    def set_state(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO app_state(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self._conn.commit()

    def add_scrape_log(
        self,
        trigger_type: str,
        status: str,
        items_found: int,
        new_items: int,
        questions_added: int,
        message: str,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO scrape_logs (
                    run_at, trigger_type, status, items_found, new_items, questions_added, message
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (_now_iso(), trigger_type, status, items_found, new_items, questions_added, message),
            )
            self._conn.execute(
                "DELETE FROM scrape_logs WHERE id NOT IN "
                "(SELECT id FROM scrape_logs ORDER BY id DESC LIMIT 1)"
            )
            self._conn.commit()

    def get_scrape_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM scrape_logs ORDER BY id DESC LIMIT 1"
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Chapters & Book Content
    # ------------------------------------------------------------------
    def get_chapters(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM questions q WHERE q.chapter_id = c.id) AS question_count,
                       (SELECT COUNT(*) FROM practice_questions p WHERE p.chapter_number = c.chapter_number) AS practice_count
                FROM chapters c
                ORDER BY c.chapter_number ASC, c.id ASC
                """
            ).fetchall()
            return [self._decode_chapter(r) for r in rows]

    def get_chapter(self, chapter_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT c.*,
                       (SELECT COUNT(*) FROM questions q WHERE q.chapter_id = c.id) AS question_count,
                       (SELECT COUNT(*) FROM practice_questions p WHERE p.chapter_number = c.chapter_number) AS practice_count
                FROM chapters c WHERE c.id = ?
                """,
                (chapter_id,),
            ).fetchone()
            return self._decode_chapter(row) if row else None

    def _decode_chapter(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["key_points"] = json.loads(d.pop("key_points_json") or "[]")
        d["slos"] = json.loads(d.pop("slos_json") or "[]")
        d["subtopics"] = json.loads(d.pop("subtopics_json") or "[]")
        d["keywords"] = json.loads(d.pop("keywords_json") or "[]")
        d["is_bookmarked"] = bool(d.get("is_bookmarked", 0))
        d["ocr_completed"] = bool(d.get("ocr_completed", 0))
        return d

    def replace_chapters_from_book(self, chapters_data: List[Dict[str, Any]]) -> List[int]:
        """Save or update chapters extracted from the textbook TOC while preserving notes & bookmarks."""
        with self._lock:
            existing_rows = self._conn.execute(
                "SELECT id, chapter_number, notes, is_bookmarked FROM chapters"
            ).fetchall()
            preserved = {
                r["chapter_number"]: (r["notes"], r["is_bookmarked"])
                for r in existing_rows
            }

            self._conn.execute("UPDATE questions SET chapter_id = NULL")
            self._conn.execute("DELETE FROM chapters")

            new_ids: List[int] = []
            for ch in chapters_data:
                num = int(ch["chapter_number"])
                old_notes, old_bm = preserved.get(num, ("", 0))
                cur = self._conn.execute(
                    """
                    INSERT INTO chapters (
                        chapter_number, title, page_range, pdf_start_page, pdf_end_page,
                        summary, key_points_json, slos_json, subtopics_json, keywords_json,
                        raw_text, ocr_completed, notes, is_bookmarked
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        num,
                        ch["title"],
                        ch.get("page_range", ""),
                        int(ch.get("pdf_start_page", 0)),
                        int(ch.get("pdf_end_page", 0)),
                        ch.get("summary", ""),
                        json.dumps(ch.get("key_points", []), ensure_ascii=False),
                        json.dumps(ch.get("slos", []), ensure_ascii=False),
                        json.dumps(ch.get("subtopics", []), ensure_ascii=False),
                        json.dumps(ch.get("keywords", []), ensure_ascii=False),
                        ch.get("raw_text", ""),
                        1 if ch.get("ocr_completed") else 0,
                        old_notes,
                        old_bm,
                    ),
                )
                new_id = int(cur.lastrowid)
                new_ids.append(new_id)
                self._conn.execute(
                    "UPDATE practice_questions SET chapter_id = ? WHERE chapter_number = ?",
                    (new_id, num),
                )
            self._conn.commit()
            return new_ids

    def update_chapter_extracted_data(
        self,
        chapter_id: int,
        summary: str,
        key_points: List[str],
        slos: List[str],
        subtopics: List[str],
        keywords: List[str],
        raw_text: str,
        ocr_completed: bool,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE chapters
                SET summary = ?, key_points_json = ?, slos_json = ?,
                    subtopics_json = ?, keywords_json = ?, raw_text = ?, ocr_completed = ?
                WHERE id = ?
                """,
                (
                    summary,
                    json.dumps(key_points, ensure_ascii=False),
                    json.dumps(slos, ensure_ascii=False),
                    json.dumps(subtopics, ensure_ascii=False),
                    json.dumps(keywords, ensure_ascii=False),
                    raw_text,
                    1 if ocr_completed else 0,
                    chapter_id,
                ),
            )
            self._conn.commit()

    def append_chapter_slos(self, chapter_id: int, new_slos: List[str]) -> None:
        if not new_slos:
            return
        with self._lock:
            ch = self.get_chapter(chapter_id)
            if not ch:
                return
            existing = list(ch["slos"])
            seen_lower = {s.strip().lower() for s in existing}
            for s in new_slos:
                cleaned = s.strip()
                if cleaned and cleaned.lower() not in seen_lower:
                    existing.append(cleaned)
                    seen_lower.add(cleaned.lower())
            self._conn.execute(
                "UPDATE chapters SET slos_json = ? WHERE id = ?",
                (json.dumps(existing, ensure_ascii=False), chapter_id),
            )
            self._conn.commit()

    def save_chapter_notes(self, chapter_id: int, notes: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE chapters SET notes = ? WHERE id = ?", (notes, chapter_id)
            )
            self._conn.commit()

    def set_chapter_bookmark(self, chapter_id: int, bookmarked: bool) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE chapters SET is_bookmarked = ? WHERE id = ?",
                (1 if bookmarked else 0, chapter_id),
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # BIEK Scraped Items & Label Overrides
    # ------------------------------------------------------------------
    def upsert_biek_item(self, item: Dict[str, Any]) -> Tuple[int, bool]:
        now = _now_iso()
        url = item["url"].strip()
        with self._lock:
            dismissed = self._conn.execute(
                "SELECT 1 FROM dismissed_biek_urls WHERE url = ?", (url,)
            ).fetchone()
            if dismissed:
                return 0, False

            ov = self._conn.execute(
                "SELECT manual_label FROM label_overrides WHERE item_key = ?", (url,)
            ).fetchone()
            override_label = ov["manual_label"] if ov else None

            existing = self._conn.execute(
                "SELECT id, manual_label, is_new FROM biek_items WHERE url = ?",
                (url,),
            ).fetchone()

            if existing:
                effective_manual = existing["manual_label"] or override_label
                self._conn.execute(
                    """
                    UPDATE biek_items
                    SET source_id = ?, source_name = ?, category = ?, title = ?,
                        auto_label = ?, manual_label = ?, label_reason = ?,
                        detected_year = ?, last_checked_at = ?
                    WHERE id = ?
                    """,
                    (
                        item.get("source_id", "biek_official"),
                        item.get("source_name", ""),
                        item.get("category", ""),
                        item["title"],
                        item.get("auto_label", "UNSURE"),
                        effective_manual,
                        item.get("label_reason", ""),
                        item.get("detected_year", ""),
                        now,
                        existing["id"],
                    ),
                )
                self._conn.commit()
                return int(existing["id"]), False

            cur = self._conn.execute(
                """
                INSERT INTO biek_items (
                    url, source_id, source_name, category, title,
                    auto_label, manual_label, label_reason, detected_year,
                    is_new, is_downloaded, local_path, parsed_questions_count,
                    first_seen_at, last_checked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, '', 0, ?, ?)
                """,
                (
                    url,
                    item.get("source_id", "biek_official"),
                    item.get("source_name", ""),
                    item.get("category", ""),
                    item["title"],
                    item.get("auto_label", "UNSURE"),
                    override_label,
                    item.get("label_reason", ""),
                    item.get("detected_year", ""),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid), True

    def reclassify_and_clean_biek_items(self) -> None:
        """Re-apply curriculum classifier to existing DB rows so 2026/old items are removed/hidden."""
        from classifier import classify_curriculum_edition

        with self._lock:
            rows = self._conn.execute("SELECT id, title, url, category FROM biek_items").fetchall()
            for r in rows:
                lbl, reason, yr = classify_curriculum_edition(
                    title=r["title"], url=r["url"], category=r["category"]
                )
                self._conn.execute(
                    "UPDATE biek_items SET auto_label = ?, label_reason = ?, detected_year = ? WHERE id = ?",
                    (lbl, reason, yr, r["id"]),
                )
            self._conn.execute(
                "DELETE FROM biek_items WHERE COALESCE(manual_label, auto_label) = 'OLD BOOK'"
            )
            self._conn.commit()

    def get_biek_items(self, include_old: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT b.*,
                       COALESCE(b.manual_label, b.auto_label) AS effective_label,
                       EXISTS(
                           SELECT 1 FROM student_announcements sa
                           WHERE sa.biek_item_id = b.id
                       ) AS is_published_to_students
                FROM biek_items b
                ORDER BY b.is_new DESC, b.id DESC
                """
            ).fetchall()
            items = []
            for r in rows:
                d = dict(r)
                d["is_published_to_students"] = bool(d.get("is_published_to_students"))
                items.append(d)
            if not include_old:
                filtered = []
                for i in items:
                    if i["effective_label"] == "OLD BOOK":
                        continue
                    blob = f"{i.get('title', '')} {i.get('url', '')}".lower()
                    if (i.get("detected_year") == "2026" or "2026" in blob) and "2027" not in blob:
                        if i.get("manual_label") != "NEW BOOK":
                            continue
                    filtered.append(i)
                return filtered
            return items

    def get_biek_item(self, item_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT *,
                       COALESCE(manual_label, auto_label) AS effective_label
                FROM biek_items WHERE id = ?
                """,
                (item_id,),
            ).fetchone()
            return dict(row) if row else None

    def count_new_biek_items(self, include_old: bool = False) -> int:
        items = self.get_biek_items(include_old=include_old)
        return sum(1 for i in items if i.get("is_new"))

    def set_item_manual_label(self, item_id: int, label: Optional[str]) -> None:
        now = _now_iso()
        with self._lock:
            row = self._conn.execute(
                "SELECT url FROM biek_items WHERE id = ?", (item_id,)
            ).fetchone()
            if not row:
                return
            url = row["url"]
            self._conn.execute(
                "UPDATE biek_items SET manual_label = ? WHERE id = ?",
                (label, item_id),
            )
            if label:
                self._conn.execute(
                    """
                    INSERT INTO label_overrides(item_key, manual_label, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(item_key) DO UPDATE SET
                        manual_label = excluded.manual_label,
                        updated_at = excluded.updated_at
                    """,
                    (url, label, now),
                )
            else:
                self._conn.execute(
                    "DELETE FROM label_overrides WHERE item_key = ?", (url,)
                )
            self._conn.commit()

    def mark_biek_item_seen(self, item_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE biek_items SET is_new = 0 WHERE id = ?", (item_id,)
            )
            self._conn.commit()

    def mark_all_biek_seen(self) -> None:
        with self._lock:
            self._conn.execute("UPDATE biek_items SET is_new = 0")
            self._conn.commit()

    def delete_biek_item(self, item_id: int) -> bool:
        """Delete a BIEK item/notification and remember its URL so future scrapes don't re-add it."""
        now = _now_iso()
        with self._lock:
            row = self._conn.execute(
                "SELECT url FROM biek_items WHERE id = ?", (item_id,)
            ).fetchone()
            if not row:
                return False
            self._conn.execute(
                """
                INSERT INTO dismissed_biek_urls(url, dismissed_at) VALUES (?, ?)
                ON CONFLICT(url) DO UPDATE SET dismissed_at = excluded.dismissed_at
                """,
                (row["url"], now),
            )
            self._conn.execute("DELETE FROM biek_items WHERE id = ?", (item_id,))
            self._conn.commit()
            return True

    def update_biek_download(
        self,
        item_id: int,
        local_path: str,
        parsed_questions_count: int,
        auto_label: Optional[str] = None,
        label_reason: Optional[str] = None,
    ) -> None:
        with self._lock:
            if auto_label is not None:
                self._conn.execute(
                    """
                    UPDATE biek_items
                    SET is_downloaded = 1, local_path = ?, parsed_questions_count = ?,
                        auto_label = ?, label_reason = ?
                    WHERE id = ?
                    """,
                    (local_path, parsed_questions_count, auto_label, label_reason or "", item_id),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE biek_items
                    SET is_downloaded = 1, local_path = ?, parsed_questions_count = ?
                    WHERE id = ?
                    """,
                    (local_path, parsed_questions_count, item_id),
                )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Questions & Unsorted
    # ------------------------------------------------------------------
    def add_question_if_unique(self, q: Dict[str, Any]) -> Optional[int]:
        now = _now_iso()
        norm_hash = q["normalized_hash"]
        with self._lock:
            existing = self._conn.execute(
                "SELECT id, answer_text FROM questions WHERE normalized_hash = ?",
                (norm_hash,),
            ).fetchone()
            if existing:
                new_ans = q.get("answer_text", "").strip()
                if q.get("update_answer_if_exists") and new_ans and new_ans != (existing["answer_text"] or ""):
                    self._conn.execute(
                        """
                        UPDATE questions
                        SET answer_text = ?, topic_name = ?, chapter_id = COALESCE(?, chapter_id)
                        WHERE id = ?
                        """,
                        (new_ans, q.get("topic_name", ""), q.get("chapter_id"), existing["id"]),
                    )
                    self._conn.commit()
                return None
            cur = self._conn.execute(
                """
                INSERT INTO questions (
                    chapter_id, question_type, category, topic_name, question_text,
                    options_json, answer_text, source_type, paper_name, year,
                    source_url, normalized_hash, is_new, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    q.get("chapter_id"),
                    q["question_type"],
                    q.get("category", "Theory"),
                    q.get("topic_name", ""),
                    q["question_text"].strip(),
                    json.dumps(q.get("options", []), ensure_ascii=False),
                    q.get("answer_text", "").strip(),
                    q.get("source_type", "biek_paper"),
                    q.get("paper_name", "").strip(),
                    str(q.get("year", "")).strip(),
                    q.get("source_url", "").strip(),
                    norm_hash,
                    1 if q.get("is_new") else 0,
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def clear_book_exercises_for_chapter(self, chapter_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM questions WHERE chapter_id = ? AND source_type = 'book_exercise'",
                (chapter_id,),
            )
            self._conn.commit()

    def get_questions(
        self,
        chapter_id: Optional[int] = None,
        unsorted_only: bool = False,
        question_type: str = "",
        category: str = "",
        year: str = "",
        paper_name: str = "",
        source_type: str = "",
        search_text: str = "",
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        if unsorted_only:
            clauses.append("q.chapter_id IS NULL")
        elif chapter_id is not None:
            clauses.append("q.chapter_id = ?")
            params.append(chapter_id)

        if question_type and question_type.lower() != "all":
            clauses.append("LOWER(q.question_type) = LOWER(?)")
            params.append(question_type)

        if category and category.lower() != "all":
            clauses.append("LOWER(q.category) = LOWER(?)")
            params.append(category)

        if year and year.lower() != "all":
            clauses.append("q.year = ?")
            params.append(year)

        if paper_name and paper_name.lower() != "all":
            clauses.append("q.paper_name = ?")
            params.append(paper_name)

        if source_type and source_type.lower() != "all":
            clauses.append("q.source_type = ?")
            params.append(source_type)

        search_tokens = re.sub(r"\s+", " ", (search_text or "").strip()).split(" ")
        search_tokens = [tok for tok in search_tokens if tok]
        if search_tokens:
            clauses.append("LOWER(q.question_text) LIKE LOWER(?)")
            params.append(f"%{search_tokens[0]}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT q.*,
                   c.chapter_number,
                   c.title AS chapter_title
            FROM questions q
            LEFT JOIN chapters c ON q.chapter_id = c.id
            {where_sql}
            ORDER BY q.chapter_id IS NULL ASC, c.chapter_number ASC,
                     CASE q.question_type WHEN 'MCQ' THEN 1 WHEN 'Short' THEN 2 ELSE 3 END,
                     q.id DESC
        """
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                if search_text.strip() and not question_matches_search(d.get("question_text", ""), search_text):
                    continue
                d["options"] = json.loads(d.pop("options_json") or "[]")
                out.append(d)
            return out

    def delete_student_user(self, user_id: int) -> Tuple[bool, str]:
        """Remove a registered student account and invalidate all of its sessions."""
        uid = int(user_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, username, role FROM users WHERE id = ?",
                (uid,),
            ).fetchone()
            if not row:
                return False, "Student account not found."
            if str(row["role"] or "").lower() != "student":
                return False, "Only student accounts can be removed."
            uname = str(row["username"] or "")
            self._conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (uid,))
            self._conn.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (uid,))
            self._conn.commit()
        return True, f"Removed student account '{uname}'."

    def split_legacy_control_topics(self, chapter_number: int) -> None:
        """Move old combined Chapter 3 control questions into the new topic groups."""
        selection_topic = "Selection (if, if-else & if-elif-else)"
        loops_topic = "Loops (while, for & do-while)"
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, question_text FROM practice_questions WHERE chapter_number = ? AND topic_name = ?",
                (int(chapter_number), "Control Structures (Selection & Loops)"),
            ).fetchall()
            for row in rows:
                text = str(row["question_text"] or "").lower()
                topic = loops_topic if any(k in text for k in ("loop", "for ", "while", "repetition", "prime number", "even numbers", "continue", "break")) else selection_topic
                digest = hashlib.sha256(f"{int(chapter_number)}|{topic.lower()}|{text.strip()}".encode("utf-8")).hexdigest()[:24]
                exists = self._conn.execute(
                    "SELECT id FROM practice_questions WHERE normalized_hash = ? AND id <> ?",
                    (digest, row["id"]),
                ).fetchone()
                if exists:
                    self._conn.execute("DELETE FROM practice_questions WHERE id = ?", (row["id"],))
                else:
                    self._conn.execute(
                        "UPDATE practice_questions SET topic_name = ?, normalized_hash = ? WHERE id = ?",
                        (topic, digest, row["id"]),
                    )
            self._conn.commit()

    def count_unsorted_questions(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM questions WHERE chapter_id IS NULL"
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def get_question_filter_values(self) -> Dict[str, List[str]]:
        with self._lock:
            years = [
                r["year"]
                for r in self._conn.execute(
                    "SELECT DISTINCT year FROM questions WHERE year != '' ORDER BY year DESC"
                ).fetchall()
            ]
            papers = [
                r["paper_name"]
                for r in self._conn.execute(
                    "SELECT DISTINCT paper_name FROM questions WHERE paper_name != '' ORDER BY paper_name ASC"
                ).fetchall()
            ]
            return {"years": years, "papers": papers}

    def assign_question_chapter(self, question_id: int, chapter_id: Optional[int]) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE questions SET chapter_id = ? WHERE id = ?",
                (chapter_id, question_id),
            )
            self._conn.commit()

    def delete_questions_by_ids(self, question_ids: List[int]) -> int:
        if not question_ids:
            return 0
        with self._lock:
            placeholders = ",".join("?" for _ in question_ids)
            cur = self._conn.execute(
                f"DELETE FROM questions WHERE id IN ({placeholders})",
                question_ids,
            )
            self._conn.commit()
            return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Practise Questions (Chapters -> Topics -> Theory & Coding)
    # ------------------------------------------------------------------
    def get_practice_question(self, question_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM practice_questions WHERE id = ?", (int(question_id),)
            ).fetchone()
            if not row:
                return None
            question = dict(row)
            question["options"] = json.loads(question.pop("options_json") or "[]")
            return question

    def update_practice_question_solution(self, question_id: int, answer: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT question_text, topic_name FROM practice_questions WHERE id = ?",
                (int(question_id),),
            ).fetchone()
            if not row:
                return False
            self._conn.execute(
                "UPDATE practice_questions SET answer_or_code = ? WHERE id = ?",
                (answer.strip(), int(question_id)),
            )
            self._conn.execute(
                """
                UPDATE questions SET answer_text = ?
                WHERE question_text = ? AND topic_name = ?
                  AND source_type IN ('book_exercise', 'book_practice', 'biek_paper')
                """,
                (answer.strip(), row["question_text"], row["topic_name"]),
            )
            self._conn.commit()
            return True

    def update_question_solution(self, question_id: int, answer: str) -> bool:
        """Persist a normalized solution for a source question."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE questions SET answer_text = ? WHERE id = ?",
                (answer.strip(), int(question_id)),
            )
            self._conn.commit()
            return bool(cur.rowcount)

    def add_practice_question_if_unique(self, pq: Dict[str, Any]) -> Optional[int]:
        now = _now_iso()
        with self._lock:
            existing = self._conn.execute(
                "SELECT id, answer_or_code FROM practice_questions WHERE normalized_hash = ?",
                (pq["normalized_hash"],),
            ).fetchone()
            if existing:
                new_ans = pq.get("answer_or_code", "").strip()
                if pq.get("update_answer_if_exists") and new_ans and new_ans != (existing["answer_or_code"] or ""):
                    self._conn.execute(
                        """
                        UPDATE practice_questions
                        SET answer_or_code = ?, topic_name = ?, chapter_id = COALESCE(?, chapter_id)
                        WHERE id = ?
                        """,
                        (new_ans, pq["topic_name"].strip(), pq.get("chapter_id"), existing["id"]),
                    )
                    self._conn.commit()
                return None
            cur = self._conn.execute(
                """
                INSERT INTO practice_questions (
                    chapter_id, chapter_number, topic_name, category, question_type,
                    marks, question_text, options_json, answer_or_code, source_ref,
                    normalized_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pq.get("chapter_id"),
                    int(pq.get("chapter_number", 0)),
                    pq["topic_name"].strip(),
                    pq.get("category", "Theory"),
                    pq.get("question_type", "Short"),
                    int(pq.get("marks", 3)),
                    pq["question_text"].strip(),
                    json.dumps(pq.get("options", []), ensure_ascii=False),
                    pq.get("answer_or_code", "").strip(),
                    pq.get("source_ref", "BIEK 2027 Caliber").strip(),
                    pq["normalized_hash"],
                    now,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_practice_question(self, question_id: int, pq: Dict[str, Any]) -> bool:
        with self._lock:
            old = self._conn.execute(
                "SELECT source_ref, question_text FROM practice_questions WHERE id = ?", (question_id,)
            ).fetchone()
            if not old:
                return False
            try:
                cur = self._conn.execute(
                    """
                    UPDATE practice_questions
                    SET chapter_id = ?, chapter_number = ?, topic_name = ?, category = ?,
                        question_type = ?, marks = ?, question_text = ?, options_json = ?,
                        answer_or_code = ?, normalized_hash = ?
                    WHERE id = ?
                    """,
                    (
                        pq.get("chapter_id"), int(pq["chapter_number"]), pq["topic_name"].strip(),
                        pq.get("category", "Theory"), pq.get("question_type", "Short"),
                        int(pq.get("marks", 3)), pq["question_text"].strip(),
                        json.dumps(pq.get("options", []), ensure_ascii=False),
                        pq.get("answer_or_code", "").strip(), pq["normalized_hash"], question_id,
                    ),
                )
                if cur.rowcount > 0:
                    self._conn.execute(
                        """
                        UPDATE questions
                        SET chapter_id = ?, question_type = ?, category = ?, topic_name = ?,
                            question_text = ?, options_json = ?, answer_text = ?, normalized_hash = ?
                        WHERE source_type = 'biek_paper' AND paper_name = ? AND question_text = ?
                        """,
                        (
                            pq.get("chapter_id"), pq.get("question_type", "Short"),
                            pq.get("category", "Theory"), pq["topic_name"].strip(),
                            pq["question_text"].strip(), json.dumps(pq.get("options", []), ensure_ascii=False),
                            pq.get("answer_or_code", "").strip(),
                            compute_question_hash(
                                pq.get("question_type", "Short"), pq["question_text"].strip(), pq.get("options", [])
                            ),
                            old["source_ref"], old["question_text"],
                        ),
                    )
                self._conn.commit()
                return cur.rowcount > 0
            except sqlite3.IntegrityError:
                self._conn.rollback()
                return False

    def delete_practice_question(self, question_id: int) -> bool:
        with self._lock:
            old = self._conn.execute(
                "SELECT source_ref, question_text FROM practice_questions WHERE id = ?", (question_id,)
            ).fetchone()
            if not old:
                return False
            cur = self._conn.execute("DELETE FROM practice_questions WHERE id = ?", (question_id,))
            self._conn.execute(
                "DELETE FROM questions WHERE source_type = 'biek_paper' AND paper_name = ? AND question_text = ?",
                (old["source_ref"], old["question_text"]),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def delete_practice_questions_by_source(self, source_ref: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM practice_questions WHERE source_ref = ?", (source_ref,)
            )
            self._conn.execute(
                "DELETE FROM questions WHERE source_type = 'biek_paper' AND paper_name = ?",
                (source_ref,),
            )
            self._conn.commit()
            return int(cur.rowcount)

    def get_practice_source_refs(self) -> List[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT source_ref FROM practice_questions WHERE source_ref <> ''"
            ).fetchall()
            return [str(row[0]) for row in rows]

    def count_practice_questions_by_source(self, source_ref: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM practice_questions WHERE source_ref = ?", (source_ref,)
            ).fetchone()
            return int(row[0]) if row else 0

    def register_practice_pdf_import(
        self, source_ref: str, original_name: str, stored_path: str, question_count: int
    ) -> int:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO practice_pdf_imports (source_ref, original_name, stored_path, question_count, imported_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_ref) DO UPDATE SET
                    original_name = excluded.original_name,
                    stored_path = excluded.stored_path,
                    question_count = excluded.question_count,
                    imported_at = excluded.imported_at
                """,
                (source_ref, original_name, stored_path, int(question_count), _now_iso()),
            )
            row = self._conn.execute(
                "SELECT id FROM practice_pdf_imports WHERE source_ref = ?", (source_ref,)
            ).fetchone()
            self._conn.commit()
            return int(row[0])

    def get_practice_pdf_imports(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM practice_pdf_imports ORDER BY imported_at DESC, id DESC"
            ).fetchall()
            return [dict(row) for row in rows]

    def delete_practice_pdf_import(self, import_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM practice_pdf_imports WHERE id = ?", (import_id,)
            ).fetchone()
            if not row:
                return None
            record = dict(row)
            self._conn.execute("DELETE FROM practice_questions WHERE source_ref = ?", (record["source_ref"],))
            self._conn.execute(
                "DELETE FROM questions WHERE paper_name = ? AND source_type = 'biek_paper'",
                (record["source_ref"],),
            )
            self._conn.execute("DELETE FROM practice_pdf_imports WHERE id = ?", (import_id,))
            self._conn.commit()
            return record

    def get_practice_topics_by_chapter(self) -> List[Dict[str, Any]]:
        """
        Return chapters with their list of topics and counts of Theory & Coding questions.
        """
        with self._lock:
            chapters = self.get_chapters()
            rows = self._conn.execute(
                """
                SELECT chapter_number, topic_name,
                       SUM(CASE WHEN category = 'Theory' THEN 1 ELSE 0 END) AS theory_count,
                       SUM(CASE WHEN category = 'Coding' THEN 1 ELSE 0 END) AS coding_count,
                       COUNT(*) AS total_count
                FROM practice_questions
                GROUP BY chapter_number, topic_name
                ORDER BY chapter_number ASC, topic_name ASC
                """
            ).fetchall()

            topics_by_num: Dict[int, List[Dict[str, Any]]] = {}
            for r in rows:
                topics_by_num.setdefault(int(r["chapter_number"]), []).append(dict(r))

            out: List[Dict[str, Any]] = []
            seen_nums = set()
            for ch in chapters:
                num = int(ch["chapter_number"])
                seen_nums.add(num)
                topic_rows = topics_by_num.get(num, [])
                # The decoded chapter subtopics retain the sequence found in the
                # loaded textbook. Use that sequence before alphabetical fallbacks.
                def topic_key(topic: Dict[str, Any]) -> Tuple[int, str]:
                    normalized = "".join(c.lower() for c in topic["topic_name"] if c.isalnum())
                    for idx, subtopic in enumerate(ch.get("subtopics", [])):
                        ref = "".join(c.lower() for c in subtopic if c.isalnum())
                        if normalized == ref or normalized in ref or ref in normalized:
                            return idx, normalized
                    return len(ch.get("subtopics", [])), normalized
                topic_rows.sort(key=topic_key)
                out.append(
                    {
                        "chapter_id": ch["id"],
                        "chapter_number": num,
                        "chapter_title": ch["title"],
                        "topics": topic_rows,
                    }
                )
            # Include any practice chapter numbers not yet in chapters table
            for num in sorted(topics_by_num.keys()):
                if num not in seen_nums:
                    out.append(
                        {
                            "chapter_id": None,
                            "chapter_number": num,
                            "chapter_title": f"Unit {num}",
                            "topics": topics_by_num[num],
                        }
                    )
            return out

    def get_practice_questions(
        self,
        chapter_number: Optional[int] = None,
        topic_name: str = "",
        category: str = "",
        question_type: str = "",
        search_text: str = "",
        source_ref: str = "",
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        if chapter_number is not None:
            clauses.append("chapter_number = ?")
            params.append(int(chapter_number))
        if topic_name:
            clauses.append("topic_name = ?")
            params.append(topic_name)
        if source_ref:
            clauses.append("source_ref = ?")
            params.append(source_ref)
        if category and category.lower() != "all":
            clauses.append("LOWER(category) = LOWER(?)")
            params.append(category)
        if question_type and question_type.lower() != "all":
            clauses.append("LOWER(question_type) = LOWER(?)")
            params.append(question_type)
        search_tokens = re.sub(r"\s+", " ", (search_text or "").strip()).split(" ")
        search_tokens = [tok for tok in search_tokens if tok]
        if search_tokens:
            clauses.append("LOWER(question_text) LIKE LOWER(?)")
            params.append(f"%{search_tokens[0]}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM practice_questions
            {where_sql}
            ORDER BY chapter_number ASC, topic_name ASC,
                     CASE category WHEN 'Theory' THEN 1 ELSE 2 END,
                     CASE question_type WHEN 'MCQ' THEN 1 WHEN 'Short' THEN 2 ELSE 3 END,
                     id ASC
        """
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                if search_text.strip() and not question_matches_search(d.get("question_text", ""), search_text):
                    continue
                d["options"] = json.loads(d.pop("options_json") or "[]")
                out.append(d)
            return out

    def delete_student_user(self, user_id: int) -> Tuple[bool, str]:
        """Remove a registered student account and invalidate all of its sessions."""
        uid = int(user_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, username, role FROM users WHERE id = ?",
                (uid,),
            ).fetchone()
            if not row:
                return False, "Student account not found."
            if str(row["role"] or "").lower() != "student":
                return False, "Only student accounts can be removed."
            uname = str(row["username"] or "")
            self._conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (uid,))
            self._conn.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (uid,))
            self._conn.commit()
        return True, f"Removed student account '{uname}'."

    def clean_legacy_practice_and_model_rows(self) -> None:
        """
        Clean legacy misfiled practice/model rows (e.g. Ch 0 'Uploaded PDF Practice',
        'BIEK Paper (2027)', pre-upgrade 'BIEK 2027 Caliber Practice' mis-mapped to Ch 2,
        or un-decoded PDF PUA symbols) before repopulating structured topic banks.
        """
        with self._lock:
            self._conn.execute(
                """
                DELETE FROM practice_questions
                WHERE chapter_number = 0
                   OR topic_name IN ('BIEK Paper (2027)', 'Uploaded PDF Practice')
                   OR source_ref IN (
                        'BIEK 2027 Caliber Practice',
                        'Computer Science I (New Book) Model Paper 2027 Onward'
                   )
                   OR question_text LIKE ?
                   OR question_text LIKE ?
                """,
                ("%\uf03d%", "%\uf053%"),
            )
            self._conn.execute(
                """
                DELETE FROM questions
                WHERE source_type = 'biek_paper'
                  AND paper_name = 'Computer Science I (New Book) Model Paper 2027 Onward'
                """
            )
            self._conn.commit()

    def clean_practice_concept_duplicates(self) -> int:
        """
        Remove concept-duplicate rows from `practice_questions` (comparing MCQs with MCQs
        and Subjective Short/Long with Subjective) while preserving every `BIEK 2027 Model Paper`
        question first, then Textbook Exercise, then BIEK 2027 Caliber / custom entries.
        """
        def source_priority(src: str) -> int:
            low = (src or "").strip().lower()
            if low == "biek 2027 model paper":
                return 4
            if "model paper" in low and "caliber" not in low:
                return 3
            if low == "textbook exercise":
                return 2
            return 1

        with self._lock:
            rows = self._conn.execute(
                "SELECT id, question_type, question_text, answer_or_code, source_ref FROM practice_questions ORDER BY id ASC"
            ).fetchall()
            ranked = sorted(
                (dict(r) for r in rows),
                key=lambda r: (
                    source_priority(str(r.get("source_ref") or "")),
                    len(str(r.get("answer_or_code") or "").strip()),
                    -int(r["id"]),
                ),
                reverse=True,
            )
            kept_by_group: Dict[str, List[str]] = {"MCQ": [], "SUBJ": []}
            drop_ids: List[int] = []
            for row in ranked:
                group = "MCQ" if row.get("question_type") == "MCQ" else "SUBJ"
                qtext = str(row.get("question_text") or "").strip()
                if any(are_same_concept_questions(qtext, prev) for prev in kept_by_group[group]):
                    drop_ids.append(int(row["id"]))
                else:
                    kept_by_group[group].append(qtext)
            if not drop_ids:
                return 0
            placeholders = ",".join("?" for _ in drop_ids)
            cur = self._conn.execute(
                f"DELETE FROM practice_questions WHERE id IN ({placeholders})",
                drop_ids,
            )
            self._conn.commit()
            return int(cur.rowcount)

    # ------------------------------------------------------------------
    # Users, Password Hashing, MFA & Sessions
    # ------------------------------------------------------------------
    def ensure_default_users(self) -> None:
        """Seed admin/admin and student/student using salted PBKDF2-SHA256 hashes."""
        now = _now_iso()
        with self._lock:
            if self._is_postgres:
                existing = self._conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
                if existing:
                    self._conn.commit()
                    return
                initial_users = [
                    ("admin", "admin", os.environ.get("ADMIN_INITIAL_PASSWORD", "")),
                    ("student", "student", os.environ.get("STUDENT_INITIAL_PASSWORD", "")),
                ]
                if any(not password for _, _, password in initial_users):
                    raise RuntimeError(
                        "For a new Supabase database, set ADMIN_INITIAL_PASSWORD and "
                        "STUDENT_INITIAL_PASSWORD, or migrate the existing local database first."
                    )
            else:
                initial_users = [("admin", "admin", "admin"), ("student", "student", "student")]
            for uname, role, default_pw in initial_users:
                self._conn.execute(
                    """
                    INSERT INTO users
                        (username, role, password_hash, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(username) DO NOTHING
                    """,
                    (uname, role, hash_password(default_pw), now, now),
                )
            self._conn.commit()

    def create_mfa_challenge(self, token: str, user_id: int, expires_at: float) -> None:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._lock:
            self._conn.execute("DELETE FROM mfa_challenges WHERE expires_at <= ?", (time.time(),))
            self._conn.execute(
                "INSERT INTO mfa_challenges(token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, int(user_id), float(expires_at)),
            )
            self._conn.commit()

    def get_mfa_challenge(self, token: str) -> Optional[Dict[str, Any]]:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._lock:
            row = self._conn.execute(
                "SELECT user_id, expires_at FROM mfa_challenges WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= time.time():
                self._conn.execute("DELETE FROM mfa_challenges WHERE token_hash = ?", (token_hash,))
                self._conn.commit()
                return None
            return dict(row)

    def delete_mfa_challenge(self, token: str) -> None:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._lock:
            self._conn.execute("DELETE FROM mfa_challenges WHERE token_hash = ?", (token_hash,))
            self._conn.commit()

    def get_user(self, username: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE LOWER(username) = LOWER(?)",
                ((username or "").strip(),),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
            return dict(row) if row else None

    def authenticate_user_password(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        user = self.get_user(username)
        if not user or not verify_password(password, user["password_hash"]):
            return None
        return user

    def set_user_pending_mfa(self, user_id: int, secret: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE users SET mfa_pending_secret = ?, updated_at = ? WHERE id = ?",
                (secret, _now_iso(), int(user_id)),
            )
            self._conn.commit()

    def enable_user_mfa(self, user_id: int, secret: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE users
                SET mfa_secret = ?, mfa_pending_secret = '', mfa_enabled = 1, updated_at = ?
                WHERE id = ?
                """,
                (secret, _now_iso(), int(user_id)),
            )
            self._conn.commit()

    def disable_user_mfa(self, user_id: int) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE users
                SET mfa_secret = '', mfa_pending_secret = '', mfa_enabled = 0, updated_at = ?
                WHERE id = ?
                """,
                (_now_iso(), int(user_id)),
            )
            self._conn.commit()

    def update_user_password(self, user_id: int, new_password: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (hash_password(new_password), _now_iso(), int(user_id)),
            )
            self._conn.commit()

    def create_student_user(
        self, username: str, password: str, center_name: str, security_code: str
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Register a new student account with center name and hashed security code (MFA always disabled)."""
        uname = (username or "").strip()
        cname = (center_name or "").strip()
        scode = (security_code or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", uname):
            return (
                False,
                "Username must be 3–32 characters using letters, numbers, '.', '_' or '-'.",
                None,
            )
        if uname.lower() == "admin":
            return False, "That username is reserved.", None
        if len(password or "") < 4:
            return False, "Password must be at least 4 characters.", None
        if len(cname) < 2 or len(cname) > 120:
            return False, "Enter a valid Center Name (2–120 characters).", None
        if len(scode) < 4 or len(scode) > 64:
            return False, "Security code must be 4–64 characters.", None

        now = _now_iso()
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                (uname,),
            ).fetchone()
            if existing:
                return False, "That username is already taken. Please choose another or sign in.", None
            cur = self._conn.execute(
                """
                INSERT INTO users (
                    username, role, password_hash, center_name, security_code_hash,
                    mfa_secret, mfa_pending_secret, mfa_enabled, created_at, updated_at
                ) VALUES (?, 'student', ?, ?, ?, '', '', 0, ?, ?)
                """,
                (uname, hash_password(password), cname, hash_password(scode), now, now),
            )
            new_id = int(cur.lastrowid)
            self._conn.commit()
            user = self.get_user_by_id(new_id)
            return True, "Account created. Please sign in.", user

    def reset_student_password_with_security_code(
        self,
        username: str,
        security_code: str,
        new_password: str,
        *,
        clear_sessions: bool = True,
    ) -> Tuple[bool, str]:
        """Allow a student to change/reset their password after verifying their security code."""
        uname = (username or "").strip()
        scode = (security_code or "").strip()
        if not uname or not scode:
            return False, "Username and security code are required."
        if len(new_password or "") < 4:
            return False, "New password must be at least 4 characters."
        user = self.get_user(uname)
        if not user or user.get("role") != "student":
            return False, "Invalid student username or security code."
        sec_hash = str(user.get("security_code_hash") or "")
        if not sec_hash:
            return (
                False,
                "No security code is configured on this student account. Ask Admin to reset it or sign up a new account.",
            )
        if not verify_password(scode, sec_hash):
            return False, "Incorrect security code."

        with self._lock:
            self._conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (hash_password(new_password), _now_iso(), int(user["id"])),
            )
            if clear_sessions:
                self._conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (int(user["id"]),))
            self._conn.commit()
        return True, "Password updated! You can now sign in with your new password."

    def get_student_accounts(self) -> List[Dict[str, Any]]:
        """List registered student accounts safely without exposing password or security hashes."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, username, COALESCE(center_name, '') AS center_name,
                       CASE WHEN COALESCE(security_code_hash, '') <> '' THEN 1 ELSE 0 END AS has_security_code,
                       created_at, updated_at
                FROM users
                WHERE role = 'student'
                ORDER BY id DESC
                """
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["has_security_code"] = bool(d.get("has_security_code"))
                out.append(d)
            return out

    def delete_student_user(self, user_id: int) -> Tuple[bool, str]:
        """Remove a registered student account and invalidate all of its sessions."""
        uid = int(user_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT id, username, role FROM users WHERE id = ?",
                (uid,),
            ).fetchone()
            if not row:
                return False, "Student account not found."
            if str(row["role"] or "").lower() != "student":
                return False, "Only student accounts can be removed."
            uname = str(row["username"] or "")
            self._conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (uid,))
            self._conn.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (uid,))
            self._conn.commit()
        return True, f"Removed student account '{uname}'."

    def create_auth_session(self, user: Dict[str, Any], ttl_hours: int = 24) -> str:
        raw_token = secrets.token_urlsafe(32)
        tok_hash = hash_session_token(raw_token)
        now_dt = datetime.now()
        now_s = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        exp_s = (now_dt + timedelta(hours=ttl_hours)).strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            self._conn.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (now_s,))
            self._conn.execute(
                """
                INSERT INTO auth_sessions
                    (token_hash, user_id, username, role, mfa_verified_until, created_at, expires_at)
                VALUES (?, ?, ?, ?, '', ?, ?)
                """,
                (tok_hash, int(user["id"]), user["username"], user["role"], now_s, exp_s),
            )
            self._conn.commit()
        return raw_token

    def get_auth_session(self, raw_token: str) -> Optional[Dict[str, Any]]:
        if not raw_token:
            return None
        tok_hash = hash_session_token(raw_token)
        now_s = _now_iso()
        with self._lock:
            row = self._conn.execute(
                """
                SELECT s.*, u.mfa_enabled, COALESCE(u.center_name, '') AS center_name
                FROM auth_sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ? AND s.expires_at > ?
                """,
                (tok_hash, now_s),
            ).fetchone()
            return dict(row) if row else None

    def mark_session_mfa_verified(self, raw_token: str, seconds: int = 300) -> None:
        until = (datetime.now() + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            self._conn.execute(
                "UPDATE auth_sessions SET mfa_verified_until = ? WHERE token_hash = ?",
                (until, hash_session_token(raw_token)),
            )
            self._conn.commit()

    def clear_session_mfa_verified(self, raw_token: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE auth_sessions SET mfa_verified_until = '' WHERE token_hash = ?",
                (hash_session_token(raw_token),),
            )
            self._conn.commit()

    def delete_auth_session(self, raw_token: str) -> None:
        if not raw_token:
            return
        with self._lock:
            self._conn.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (hash_session_token(raw_token),),
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Student Visibility Permissions & Question Moving
    # ------------------------------------------------------------------
    def get_student_permissions(self) -> Dict[str, Dict[str, Any]]:
        raw = self.get_state("student_permissions", "")
        if not raw:
            return sanitize_student_permissions({})
        try:
            return sanitize_student_permissions(json.loads(raw))
        except Exception:
            return sanitize_student_permissions({})

    def save_student_permissions(self, perms: Any) -> Dict[str, Dict[str, Any]]:
        cleaned = sanitize_student_permissions(perms)
        self.set_state("student_permissions", json.dumps(cleaned, ensure_ascii=False))
        return cleaned

    def move_practice_question(
        self, question_id: int, target_chapter_number: int, target_topic_name: str
    ) -> Tuple[bool, str]:
        """Move an existing practice question to another chapter and topic cleanly."""
        topic = (target_topic_name or "").strip()
        if not topic:
            return False, "Select or enter a destination topic."
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM practice_questions WHERE id = ?", (int(question_id),)
            ).fetchone()
            if not row:
                return False, "Question not found."
            ch = self._conn.execute(
                "SELECT id FROM chapters WHERE chapter_number = ?", (int(target_chapter_number),)
            ).fetchone()
            if not ch:
                return False, "Select a valid destination chapter."
            import hashlib as _hl

            new_hash = _hl.sha256(
                f"{int(target_chapter_number)}|{topic}|{row['question_text']}".lower().encode("utf-8")
            ).hexdigest()[:24]
            try:
                self._conn.execute(
                    """
                    UPDATE practice_questions
                    SET chapter_id = ?, chapter_number = ?, topic_name = ?, normalized_hash = ?
                    WHERE id = ?
                    """,
                    (int(ch["id"]), int(target_chapter_number), topic, new_hash, int(question_id)),
                )
                self._conn.commit()
                return True, ""
            except sqlite3.IntegrityError:
                self._conn.rollback()
                return False, "That exact question already exists in the selected chapter & topic."

    # ------------------------------------------------------------------
    # BIEK -> Student Announcements
    # ------------------------------------------------------------------
    def publish_biek_to_announcements(self, item_id: int) -> Optional[Dict[str, Any]]:
        """Copy/push a BIEK notification item into student_announcements."""
        with self._lock:
            item = self.get_biek_item(item_id)
            if not item:
                return None
            now_s = _now_iso()
            summary = f"{item.get('source_name', 'BIEK')} • {item.get('category', 'Notice')} • {item.get('label_reason', '')}".strip(" •")
            self._conn.execute(
                """
                INSERT INTO student_announcements
                    (biek_item_id, title, category, summary, source_name, url, detected_year, published_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(biek_item_id) DO UPDATE SET
                    title = excluded.title,
                    category = excluded.category,
                    summary = excluded.summary,
                    source_name = excluded.source_name,
                    url = excluded.url,
                    detected_year = excluded.detected_year,
                    published_at = excluded.published_at
                """,
                (
                    int(item["id"]),
                    item["title"],
                    item.get("category") or "BIEK Notice",
                    summary,
                    item.get("source_name") or "BIEK Official",
                    item.get("url") or "",
                    item.get("detected_year") or "",
                    now_s,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM student_announcements WHERE biek_item_id = ?", (int(item["id"]),)
            ).fetchone()
            return dict(row) if row else None

    def get_student_announcements(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM student_announcements ORDER BY published_at DESC, id DESC"
            ).fetchall()
            announcements = [dict(r) for r in rows]
            for announcement in announcements:
                item_id = announcement.get("biek_item_id")
                item = self.get_biek_item(int(item_id)) if item_id else None
                pdf_url = ""
                if item:
                    if item.get("local_path"):
                        pdf_url = f"/api/biek/{int(item_id)}/open-pdf"
                    elif ".pdf" in str(item.get("url") or "").lower():
                        pdf_url = str(item.get("url") or "")
                announcement["pdf_url"] = pdf_url
            return announcements

    def is_biek_published_to_students(self, item_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM student_announcements WHERE biek_item_id = ?",
                (int(item_id),),
            ).fetchone()
            return row is not None

    def remove_student_announcement(self, announcement_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM student_announcements WHERE id = ?", (int(announcement_id),)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def unpublish_biek_announcement(self, biek_item_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM student_announcements WHERE biek_item_id = ?", (int(biek_item_id),)
            )
            self._conn.commit()
            return cur.rowcount > 0


