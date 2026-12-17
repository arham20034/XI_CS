"""Copy the local XI organiser database into an empty Supabase Postgres database.

Set SUPABASE_DATABASE_URL to the Supabase Session Pooler connection string, then run:
    python scripts/migrate_sqlite_to_supabase.py

Authentication sessions are omitted. The admin account and its existing password hash are
migrated. The student account remains available, but receives a fresh random password hash;
an admin can set its new password through the existing reset flow.
"""

from __future__ import annotations

import os
import secrets
import sqlite3
from pathlib import Path

from app_config import AppPaths
from auth_manager import hash_password
from cloud_storage import SupabaseStorage
from database import Database


TABLES = (
    "chapters",
    "biek_items",
    "label_overrides",
    "dismissed_biek_urls",
    "questions",
    "practice_questions",
    "practice_pdf_imports",
    "scrape_logs",
    "app_state",
    "users",
    "student_announcements",
)
TABLES_WITH_ID = {
    "chapters", "biek_items", "questions", "practice_questions",
    "practice_pdf_imports", "scrape_logs", "users", "student_announcements",
}
DESTINATION_TABLES = TABLES + ("auth_sessions", "mfa_challenges")


def main() -> None:
    if not (os.environ.get("SUPABASE_DATABASE_URL") or os.environ.get("DATABASE_URL")):
        raise SystemExit("Set SUPABASE_DATABASE_URL to your Supabase Postgres connection string first.")

    paths = AppPaths()
    if not paths.db_path.is_file():
        raise SystemExit(f"Local SQLite database not found: {paths.db_path}")

    source = sqlite3.connect(str(paths.db_path))
    source.row_factory = sqlite3.Row
    admin_users = source.execute("SELECT * FROM users WHERE role = 'admin'").fetchall()
    student_users = source.execute("SELECT * FROM users WHERE role = 'student'").fetchall()
    if len(admin_users) != 1 or len(student_users) != 1:
        source.close()
        raise SystemExit("Migration expects exactly one local admin and one student account.")
    target = Database(paths.db_path, seed_users=False)
    try:
        for table in DESTINATION_TABLES:
            exists = target._conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]
            if exists:
                raise SystemExit(
                    f"Supabase table {table!r} already has {exists} rows. "
                    "Use an empty Supabase project so migration cannot overwrite cloud data."
                )

        copied = {}
        for table in TABLES:
            rows = (
                admin_users + student_users
                if table == "users"
                else source.execute(f'SELECT * FROM "{table}"').fetchall()
            )
            if not rows:
                copied[table] = 0
                continue
            columns = rows[0].keys()
            col_sql = ", ".join(f'"{column}"' for column in columns)
            placeholders = ", ".join("%s" for _ in columns)
            statement = f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})'
            for row in rows:
                if table == "users" and row["role"] == "student":
                    values = dict(row)
                    values["password_hash"] = hash_password(secrets.token_urlsafe(48))
                    values["mfa_secret"] = ""
                    values["mfa_pending_secret"] = ""
                    values["mfa_enabled"] = 0
                    target._conn.execute(statement, tuple(values[column] for column in columns))
                else:
                    target._conn.execute(statement, tuple(row[column] for column in columns))
            copied[table] = len(rows)

        for table in TABLES_WITH_ID:
            target._conn.execute(
                "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                f"COALESCE(MAX(id), 1), COUNT(id) > 0) FROM \"{table}\"",
                (table,),
            )

        storage = SupabaseStorage()
        biek_files = source.execute(
            "SELECT id, local_path FROM biek_items WHERE local_path <> ''"
        ).fetchall()
        practice_files = source.execute(
            "SELECT id, stored_path FROM practice_pdf_imports WHERE stored_path <> ''"
        ).fetchall()
        existing_files = [
            row["local_path"] for row in biek_files if Path(row["local_path"]).is_file()
        ] + [row["stored_path"] for row in practice_files if Path(row["stored_path"]).is_file()]
        if existing_files and not storage.enabled:
            raise SystemExit(
                "Local PDFs are referenced by the database. Set SUPABASE_URL and "
                "SUPABASE_SERVICE_ROLE_KEY and create the storage bucket before migrating."
            )
        if storage.enabled:
            for row in biek_files:
                local = Path(row["local_path"])
                if local.is_file():
                    reference = storage.upload(
                        f"biek/{row['id']}-{local.name}", local.read_bytes(), "application/pdf"
                    )
                    target._conn.execute(
                        "UPDATE biek_items SET local_path = ? WHERE id = ?", (reference, row["id"])
                    )
            for row in practice_files:
                local = Path(row["stored_path"])
                if local.is_file():
                    reference = storage.upload(
                        f"practice-imports/migrated-{row['id']}-{local.name}",
                        local.read_bytes(),
                        "application/pdf",
                    )
                    target._conn.execute(
                        "UPDATE practice_pdf_imports SET stored_path = ? WHERE id = ?",
                        (reference, row["id"]),
                    )
        target._conn.commit()
    except Exception:
        target._conn.rollback()
        raise
    finally:
        source.close()
        target.close()

    for table, count in copied.items():
        print(f"{table}: {count} rows")
    print("Migration complete. The admin password hash was copied; the student password must be reset by admin. Login sessions were not copied.")


if __name__ == "__main__":
    main()
