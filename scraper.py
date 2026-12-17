"""
scraper.py
Polite web scraper for sources.json (only biek.edu.pk enabled by default) plus
a Daily Automatic Scraper Scheduler that checks daily (every 24h) and on startup
if a day has passed, logging every run into SQLite.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app_config import AppPaths, load_settings, load_sources
from classifier import (
    build_chapter_profiles,
    classify_curriculum_edition,
    detect_year,
    match_text_to_chapter,
)
from database import Database
from cloud_storage import SupabaseStorage
from pdf_extractor import extract_full_pdf_text
from practice_bank import populate_practice_questions_for_chapters
from question_parser import extract_slos_from_text, parse_questions_from_text

ProgressCallback = Optional[Callable[[str], None]]

IGNORED_LINK_KEYWORDS = (
    "registration form",
    "scrutiny",
    "verification",
    "cancellation",
    "duplicate",
    "tenders",
    "ftn no",
    "tax payer",
    "authorized banks",
    "affiliated colleges",
    "proforma",
    "migration form",
    "provisional certification",
    "certificate form",
    "improvement of division",
    "special chance",
    "tutorial video",
    "facebook.com",
    "youtube.com",
    "twitter.com",
    "applyfor",
    "authbanks",
    "affcoll",
    "contactus",
    "history.asp",
    "chairman.asp",
    "bmembers.asp",
    "committees.asp",
)


def _safe_filename(name: str, ext: str = ".pdf") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    if not cleaned:
        cleaned = "document"
    if not cleaned.lower().endswith(ext):
        cleaned += ext
    return cleaned[:120]


def _infer_category(title: str, url: str, page_category: str) -> str:
    combined = f"{title} {url}".lower()
    if "model" in combined and "paper" in combined:
        return "Model Paper"
    if "syllabus" in combined or "curriculum" in combined or "scheme" in combined:
        return "Syllabus & Scheme"
    if "date" in combined and "sheet" in combined:
        return "Date Sheet"
    if "mcq" in combined:
        return "MCQs"
    if "e-sheet" in combined or "esheet" in combined:
        return "Exam Sample"
    if "notice" in combined or "circular" in combined or "notification" in combined or "press" in combined:
        return "Notice & Circular"
    return page_category or "Document"


def _is_relevant_educational_link(title: str, url: str, page_category: str) -> bool:
    low_title = title.lower()
    low_url = url.lower()
    combined = f"{low_title} {low_url}"

    if not title or len(title.strip()) < 3:
        return False
    if low_url.startswith(("#", "javascript:", "mailto:", "tel:")):
        return False
    if any(bad in combined for bad in IGNORED_LINK_KEYWORDS):
        return False

    is_pdf = ".pdf" in low_url
    edu_keywords = (
        "computer", "model paper", "syllabus", "curriculum", "date sheet", "datesheet",
        "notification", "circular", "press", "mcq", "scheme", "new book", "old book",
        "2026", "2027", "2028", "hsc", "e-sheet", "examination", "result",
    )
    if is_pdf or any(k in combined for k in edu_keywords):
        return True
    if page_category in ("Date Sheet", "Notices & Circulars", "Press Release", "MCQs"):
        return ".asp" in low_url or ".pdf" in low_url or ".jpg" in low_url
    return False


class PoliteScraper:
    """Scrapes enabled websites from sources.json politely with caching and offline resilience."""

    def __init__(self, paths: AppPaths, db: Database) -> None:
        self.paths = paths
        self.db = db
        self.storage = SupabaseStorage()
        self._last_request_ts = 0.0

    def _polite_wait(self, delay_seconds: float) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < delay_seconds:
            time.sleep(delay_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def _cache_paths(self, url: str) -> Tuple[Path, Path]:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
        return (
            self.paths.cache_dir / f"{key}.html",
            self.paths.cache_dir / f"{key}.meta.json",
        )

    def _fetch_html(
        self,
        url: str,
        headers: Dict[str, str],
        timeout: int,
        delay: float,
    ) -> Tuple[Optional[str], bool, str]:
        if getattr(self.paths, "cloud_only", self.paths.serverless):
            # Cloud/Supabase mode: fetch without writing cache files locally.
            self._polite_wait(delay)
            try:
                resp = requests.get(url, headers=dict(headers), timeout=timeout)
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                return resp.text, False, ""
            except requests.exceptions.RequestException as exc:
                return None, False, str(exc)

        html_path, meta_path = self._cache_paths(url)
        req_headers = dict(headers)

        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if meta.get("etag"):
                    req_headers["If-None-Match"] = meta["etag"]
                if meta.get("last_modified"):
                    req_headers["If-Modified-Since"] = meta["last_modified"]
            except (OSError, json.JSONDecodeError):
                pass

        self._polite_wait(delay)
        try:
            resp = requests.get(url, headers=req_headers, timeout=timeout)
            if resp.status_code == 304 and html_path.exists():
                return html_path.read_text(encoding="utf-8", errors="replace"), True, ""
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            html_text = resp.text
            html_path.write_text(html_text, encoding="utf-8")
            new_meta = {
                "url": url,
                "etag": resp.headers.get("ETag", ""),
                "last_modified": resp.headers.get("Last-Modified", ""),
                "cached_at": time.time(),
            }
            meta_path.write_text(json.dumps(new_meta), encoding="utf-8")
            return html_text, False, ""
        except requests.exceptions.RequestException as exc:
            if html_path.exists():
                return (
                    html_path.read_text(encoding="utf-8", errors="replace"),
                    True,
                    f"Offline/cached copy used ({exc.__class__.__name__})",
                )
            return None, False, str(exc)

    def extract_links_from_html(
        self,
        html: str,
        page_url: str,
        source_id: str,
        source_name: str,
        page_category: str,
    ) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html, "html.parser")
        found: List[Dict[str, Any]] = []
        seen_urls = set()

        for tag in soup.find_all("a", href=True):
            href = (tag.get("href") or "").strip()
            if not href:
                continue
            full_url = urljoin(page_url, href)
            title = re.sub(r"\s+", " ", tag.get_text(" ", strip=True)).strip()
            if not title:
                parsed_path = unquote(urlparse(full_url).path)
                title = Path(parsed_path).stem.replace("%20", " ").replace("_", " ").strip()

            if full_url in seen_urls:
                continue
            if not _is_relevant_educational_link(title, full_url, page_category):
                continue

            seen_urls.add(full_url)
            category = _infer_category(title, full_url, page_category)
            auto_label, reason, year = classify_curriculum_edition(
                title=title, url=full_url, category=category
            )
            found.append(
                {
                    "url": full_url,
                    "source_id": source_id,
                    "source_name": source_name,
                    "category": category,
                    "title": title,
                    "auto_label": auto_label,
                    "label_reason": reason,
                    "detected_year": year,
                }
            )

        for p_tag in soup.find_all(["p", "li", "div"]):
            if len(p_tag.find_all("a")) != 1:
                continue
            a_tag = p_tag.find("a", href=True)
            if not a_tag:
                continue
            full_url = urljoin(page_url, (a_tag.get("href") or "").strip())
            if ".pdf" not in full_url.lower():
                continue
            context_txt = re.sub(r"\s+", " ", p_tag.get_text(" ", strip=True)).strip()
            if 15 <= len(context_txt) <= 240:
                for item in found:
                    if item["url"] == full_url and len(item["title"]) < 25:
                        item["title"] = context_txt
                        auto_label, reason, year = classify_curriculum_edition(
                            title=context_txt, url=full_url, category=item["category"]
                        )
                        item["auto_label"] = auto_label
                        item["label_reason"] = reason
                        if year:
                            item["detected_year"] = year

        return found

    def download_and_parse_item(
        self,
        item: Dict[str, Any],
        custom_tesseract_path: str = "",
        progress_cb: ProgressCallback = None,
    ) -> Tuple[bool, str, int]:
        if getattr(self.paths, "cloud_only", self.paths.serverless):
            with tempfile.TemporaryDirectory(prefix="xi-biek-") as workspace:
                return self._download_and_parse_item_in_dir(
                    item, Path(workspace), custom_tesseract_path, progress_cb
                )
        return self._download_and_parse_item_in_dir(
            item, self.paths.downloads_dir, custom_tesseract_path, progress_cb
        )

    def _download_and_parse_item_in_dir(
        self,
        item: Dict[str, Any],
        download_dir: Path,
        custom_tesseract_path: str = "",
        progress_cb: ProgressCallback = None,
    ) -> Tuple[bool, str, int]:
        url = item["url"]
        if ".pdf" not in url.lower():
            return False, "This item is a web link (not a direct PDF file).", 0

        sources_cfg = load_sources(self.paths, self.db)
        delay = float(sources_cfg.get("request_delay_seconds", 2.0))
        timeout = int(sources_cfg.get("timeout_seconds", 25))
        headers = {"User-Agent": sources_cfg.get("user_agent", "XI-CS-TeacherOrganiser/1.0")}

        url_stem = unquote(Path(urlparse(url).path).stem)
        filename = _safe_filename(url_stem or item.get("title", "document"), ".pdf")
        local_path = download_dir / filename

        stored_reference = str(item.get("local_path", ""))
        if getattr(self.paths, "cloud_only", self.paths.serverless) and SupabaseStorage.is_reference(stored_reference) and not local_path.is_file():
            try:
                local_path.write_bytes(self.storage.download(stored_reference))
            except Exception as exc:
                return False, f"Could not restore saved PDF: {exc}", 0

        if not local_path.exists():
            if progress_cb:
                progress_cb(f"Downloading {filename}...")
            self._polite_wait(delay)
            try:
                resp = requests.get(url, headers=headers, timeout=timeout, stream=True)
                resp.raise_for_status()
                with local_path.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
            except requests.exceptions.RequestException as exc:
                return False, f"Could not download PDF: {exc}", 0

        if progress_cb:
            progress_cb(f"Extracting text & questions from {filename}...")

        try:
            text, _ocr_ok, _ocr_cnt = extract_full_pdf_text(
                local_path,
                use_ocr=True,
                custom_tesseract_path=custom_tesseract_path,
            )
        except Exception as exc:
            return False, f"PDF read error: {exc}", 0

        refined_label, refined_reason, refined_year = classify_curriculum_edition(
            title=item.get("title", ""),
            url=url,
            category=item.get("category", ""),
            pdf_text=text,
        )
        effective_label = item.get("manual_label") or refined_label

        paper_name = item.get("title", filename)
        year = refined_year or item.get("detected_year", "") or detect_year(text[:2000]) or "2026"
        category_low = item.get("category", "").lower()
        source_type = "syllabus" if ("syllabus" in category_low or "scheme" in category_low) else "biek_paper"

        chapters = self.db.get_chapters()
        profiles = build_chapter_profiles(chapters)

        added_count = 0
        parsed_questions = parse_questions_from_text(
            text=text,
            paper_name=paper_name,
            year=year,
            source_type=source_type,
            source_url=url,
        )
        for q in parsed_questions:
            match_blob = q["question_text"] + " " + " ".join(q.get("options", []))
            ch_id, _score = match_text_to_chapter(match_blob, profiles, min_score=1.8)
            q["chapter_id"] = ch_id
            q["is_new"] = True
            if self.db.add_question_if_unique(q) is not None:
                added_count += 1

        if source_type == "syllabus":
            slos = extract_slos_from_text(text)
            for slo in slos:
                ch_id, _score = match_text_to_chapter(slo, profiles, min_score=2.5)
                if ch_id is not None:
                    self.db.append_chapter_slos(ch_id, [slo])

        saved_path = str(local_path)
        if getattr(self.paths, "cloud_only", self.paths.serverless) or (self.db.is_postgres and self.storage.enabled):
            try:
                saved_path = self.storage.upload(
                    f"biek/{item['id']}-{filename}", local_path.read_bytes(), "application/pdf"
                )
            except Exception as exc:
                return False, f"Could not save PDF to Supabase Storage: {exc}", 0

        self.db.update_biek_download(
            item_id=item["id"],
            local_path=saved_path,
            parsed_questions_count=added_count,
            auto_label=refined_label,
            label_reason=refined_reason,
        )
        populate_practice_questions_for_chapters(self.db)
        return (
            True,
            f"Saved {filename} ({effective_label}): added {added_count} new questions.",
            added_count,
        )

    def check_all_sources(
        self,
        auto_download_new_cs: bool = True,
        custom_tesseract_path: str = "",
        trigger_type: str = "manual",
        progress_cb: ProgressCallback = None,
    ) -> Dict[str, Any]:
        cfg = load_sources(self.paths, self.db)
        delay = float(cfg.get("request_delay_seconds", 2.0))
        timeout = int(cfg.get("timeout_seconds", 20))
        headers = {"User-Agent": cfg.get("user_agent", "XI-CS-TeacherOrganiser/1.0")}

        enabled_sources = [s for s in cfg.get("sources", []) if s.get("enabled")]
        if not enabled_sources:
            res = {
                "ok": False,
                "offline": False,
                "message": "No sources are enabled in sources.json.",
                "total_found": 0,
                "brand_new": 0,
                "questions_added": 0,
            }
            self.db.add_scrape_log(trigger_type, "skipped", 0, 0, 0, res["message"])
            return res

        total_found = 0
        brand_new = 0
        questions_added = 0
        errors: List[str] = []
        pages_checked = 0

        for src in enabled_sources:
            src_id = src.get("id", "custom")
            src_name = src.get("name", src_id)
            for page_info in src.get("pages", []):
                page_url = page_info.get("url", "").strip()
                page_cat = page_info.get("category", "General")
                if not page_url:
                    continue
                pages_checked += 1
                if progress_cb:
                    progress_cb(f"Checking {src_name} ({page_cat})...")

                html, _from_cache, err = self._fetch_html(page_url, headers, timeout, delay)
                if html is None:
                    errors.append(f"{page_cat}: {err}")
                    continue
                if err:
                    errors.append(f"{page_cat}: {err}")

                items = self.extract_links_from_html(
                    html=html,
                    page_url=page_url,
                    source_id=src_id,
                    source_name=src_name,
                    page_category=page_cat,
                )
                for item in items:
                    if item.get("auto_label") == "OLD BOOK":
                        continue
                    item_blob = f"{item.get('title', '')} {item.get('url', '')}".lower()
                    if (item.get("detected_year") == "2026" or "2026" in item_blob) and "2027" not in item_blob:
                        continue

                    total_found += 1
                    item_id, is_new = self.db.upsert_biek_item(item)
                    if item_id == 0:
                        continue
                    if is_new:
                        brand_new += 1

                    if auto_download_new_cs and ".pdf" in item["url"].lower():
                        title_low = f"{item['title']} {item['url']}".lower()
                        is_cs_or_syllabus = any(
                            k in title_low
                            for k in ("computer", "syllabus", "curriculum", "mcq")
                        )
                        db_item = self.db.get_biek_item(item_id)
                        if db_item:
                            eff = db_item["effective_label"]
                            if (
                                eff == "NEW BOOK"
                                and is_cs_or_syllabus
                                and not db_item["is_downloaded"]
                            ):
                                ok, _msg, added = self.download_and_parse_item(
                                    db_item,
                                    custom_tesseract_path=custom_tesseract_path,
                                    progress_cb=progress_cb,
                                )
                                if ok:
                                    questions_added += added

        self.db.reclassify_and_clean_biek_items()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.db.set_state("last_scrape_at", now_str)

        if total_found == 0 and errors:
            msg = (
                "Could not reach BIEK website (you may be offline or the site is down). "
                "Saved chapters and cached questions remain available offline."
            )
            self.db.add_scrape_log(trigger_type, "offline", 0, 0, 0, msg)
            return {
                "ok": False,
                "offline": True,
                "message": msg,
                "details": "; ".join(errors[:3]),
                "total_found": 0,
                "brand_new": 0,
                "questions_added": 0,
            }

        status_msg = (
            f"Checked {pages_checked} page(s): found {total_found} relevant items "
            f"({brand_new} brand new, {questions_added} new questions imported)."
        )
        if errors:
            status_msg += " Some pages used cached data."

        self.db.add_scrape_log(
            trigger_type,
            "ok" if not errors else "partial",
            total_found,
            brand_new,
            questions_added,
            status_msg,
        )
        return {
            "ok": True,
            "offline": bool(errors),
            "message": status_msg,
            "total_found": total_found,
            "brand_new": brand_new,
            "questions_added": questions_added,
        }


class DailyScraperScheduler:
    """
    Runs inside the localhost app to scrape daily (every 24h by default) AND
    immediately after startup if >= 24h have elapsed since the previous scrape.
    """

    def __init__(self, paths: AppPaths, db: Database) -> None:
        self.paths = paths
        self.db = db
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.is_running_scrape: bool = False
        self.live_status: str = "Idle"

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def get_schedule_info(self) -> Dict[str, Any]:
        settings = load_settings(self.paths, self.db)
        interval_hours = max(1, int(settings.get("daily_scrape_interval_hours", 24)))
        last_str = self.db.get_state("last_scrape_at", "")
        next_str = ""
        if last_str:
            try:
                last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
                next_dt = last_dt + timedelta(hours=interval_hours)
                next_str = next_dt.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        return {
            "enabled": bool(settings.get("daily_scrape_enabled", True)),
            "interval_hours": interval_hours,
            "last_scrape_at": last_str or "Never",
            "next_scrape_at": next_str or "Soon",
            "is_scraping": self.is_running_scrape,
            "live_status": self.live_status,
        }

    def run_now(self, trigger_type: str = "manual") -> Dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            return {"ok": False, "message": "A scrape check is already running."}
        try:
            self.is_running_scrape = True
            self.live_status = "Starting check..."
            settings = load_settings(self.paths, self.db)
            scraper = PoliteScraper(self.paths, self.db)
            res = scraper.check_all_sources(
                auto_download_new_cs=True,
                custom_tesseract_path=str(settings.get("tesseract_cmd", "")),
                trigger_type=trigger_type,
                progress_cb=lambda msg: setattr(self, "live_status", msg),
            )
            self.live_status = res.get("message", "Done")
            return res
        finally:
            self.is_running_scrape = False
            self._lock.release()

    def _is_due(self) -> bool:
        settings = load_settings(self.paths, self.db)
        if not settings.get("daily_scrape_enabled", True):
            return False
        interval_hours = max(1, int(settings.get("daily_scrape_interval_hours", 24)))
        last_str = self.db.get_state("last_scrape_at", "")
        if not last_str:
            return bool(settings.get("auto_check_on_startup", True))
        try:
            last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
            return datetime.now() - last_dt >= timedelta(hours=interval_hours)
        except ValueError:
            return True

    def _loop(self) -> None:
        # Short startup pause so localhost server binds immediately first
        if self._stop_event.wait(2.0):
            return
        while not self._stop_event.is_set():
            if self._is_due():
                last_str = self.db.get_state("last_scrape_at", "")
                trig = "startup" if not last_str else "daily_auto"
                self.run_now(trigger_type=trig)
            # Poll every 60 seconds for next daily window
            self._stop_event.wait(60.0)
