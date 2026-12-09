"""
book_parser.py
Automatically reads the Table of Contents from a loaded textbook PDF (or pasted TOC text),
detects PDF page offsets, and extracts per-chapter sub-topics, SLOs, summaries, key points,
and end-of-chapter book exercises (using PyMuPDF + OCR fallback).
Never hardcodes any chapter list.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import app_config  # noqa: F401

try:
    import pymupdf as fitz  # PyMuPDF
except ImportError:
    try:
        import fitz  # type: ignore[no-redef]
    except ImportError:
        fitz = None  # type: ignore[assignment]

from classifier import tokenize
from pdf_extractor import extract_pdf_pages, is_ocr_available, ocr_pdf_page
from question_parser import extract_slos_from_text, parse_questions_from_text

ProgressCallback = Optional[Callable[[int, int, str], None]]


def _clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def parse_toc_from_text(toc_text: str) -> List[Dict[str, Any]]:
    """
    Parse a Table of Contents from pasted text or extracted PDF TOC text.
    Handles:
      - Single-line: '1  Computer Systems  01 - 70'
      - Single-line: 'Chapter 1: Computer Systems (1-70)' or 'Unit 1 - Computer Systems'
      - Multi-line column layout (like STBB PDFs):
            1
            Computer Systems
            01 - 70
      - Optional sub-topics beneath each chapter ('1.1 ...' or '- ...' or '  Topic Name')
    Returns a list of chapter dicts sorted by chapter_number.
    """
    raw_lines = [ln.rstrip() for ln in toc_text.splitlines()]
    lines = [ln.strip() for ln in raw_lines if ln.strip()]

    chapters: List[Dict[str, Any]] = []
    seen_nums = set()

    # Pattern 1: Single line with optional 'Chapter'/'Unit', number, title, and optional page range
    single_line_re = re.compile(
        r"^(?:(?:chapter|unit)\s*[:.\-]?\s*)?(\d{1,2})\s*[\).:\-]?\s+"
        r"([A-Za-z][A-Za-z0-9\s,&/\-–'()]+?)"
        r"(?:\s+(\d{1,3}\s*[-–]\s*\d{1,3}|\d{1,3}))?\s*$",
        re.IGNORECASE,
    )
    page_range_re = re.compile(r"^(\d{1,3})\s*[-–]\s*(\d{1,3})$")
    subtopic_re = re.compile(r"^(\d{1,2}\.\d+(?:\.\d+)?\s+.+|[•\-\*]\s+.+)$")

    skip_headers = {
        "contents", "table of contents", "chapter", "no.", "chapter no.",
        "unit name", "page", "page no.", "page no", "glossary", "teaching guide",
        "index", "preface", "bibliography", "appendix",
    }

    i = 0
    while i < len(lines):
        ln = _clean_line(lines[i])
        low = ln.lower()

        if low in skip_headers or low.startswith("page "):
            i += 1
            continue

        # Check multi-line column layout: standalone chapter number (1..30)
        if re.fullmatch(r"\d{1,2}", ln):
            ch_num = int(ln)
            if 1 <= ch_num <= 30 and ch_num not in seen_nums and i + 1 < len(lines):
                next_ln = _clean_line(lines[i + 1])
                if (
                    next_ln.lower() not in skip_headers
                    and not re.fullmatch(r"\d{1,3}(?:\s*[-–]\s*\d{1,3})?", next_ln)
                    and re.search(r"[A-Za-z]{2,}", next_ln)
                ):
                    page_range = ""
                    start_p, end_p = 0, 0
                    step = 2
                    if i + 2 < len(lines):
                        third_ln = _clean_line(lines[i + 2])
                        pm = page_range_re.match(third_ln)
                        if pm:
                            start_p, end_p = int(pm.group(1)), int(pm.group(2))
                            page_range = f"{start_p:02d} - {end_p:02d}"
                            step = 3
                        elif re.fullmatch(r"\d{1,3}", third_ln):
                            start_p = int(third_ln)
                            page_range = str(start_p)
                            step = 3
                    chapters.append(
                        {
                            "chapter_number": ch_num,
                            "title": next_ln,
                            "page_range": page_range,
                            "printed_start_page": start_p,
                            "printed_end_page": end_p,
                            "subtopics": [],
                        }
                    )
                    seen_nums.add(ch_num)
                    i += step
                    continue

        # Check sub-topic line belonging to last parsed chapter
        if chapters and subtopic_re.match(ln):
            st_num_m = re.match(r"^(\d{1,2})\.\d+", ln)
            if not st_num_m or int(st_num_m.group(1)) == chapters[-1]["chapter_number"]:
                cleaned_st = re.sub(r"^[•\-\*]\s*", "", ln).strip()
                chapters[-1]["subtopics"].append(cleaned_st)
                i += 1
                continue

        # Check single-line chapter format
        sm = single_line_re.match(ln)
        if sm:
            ch_num = int(sm.group(1))
            title = sm.group(2).strip(" .:-")
            pr = (sm.group(3) or "").strip()
            if (
                1 <= ch_num <= 30
                and ch_num not in seen_nums
                and title.lower() not in skip_headers
                and not title.lower().startswith(("glossary", "teaching guide"))
            ):
                start_p, end_p = 0, 0
                if pr:
                    pm = page_range_re.match(pr)
                    if pm:
                        start_p, end_p = int(pm.group(1)), int(pm.group(2))
                        pr = f"{start_p:02d} - {end_p:02d}"
                    elif pr.isdigit():
                        start_p = int(pr)
                chapters.append(
                    {
                        "chapter_number": ch_num,
                        "title": title,
                        "page_range": pr,
                        "printed_start_page": start_p,
                        "printed_end_page": end_p,
                        "subtopics": [],
                    }
                )
                seen_nums.add(ch_num)
                i += 1
                continue

        i += 1

    # Fill missing end pages from next chapter's start page if only start pages were given
    for idx, ch in enumerate(chapters):
        if ch["printed_start_page"] > 0 and ch["printed_end_page"] == 0:
            if idx + 1 < len(chapters) and chapters[idx + 1]["printed_start_page"] > ch["printed_start_page"]:
                ch["printed_end_page"] = chapters[idx + 1]["printed_start_page"] - 1
                ch["page_range"] = f"{ch['printed_start_page']} - {ch['printed_end_page']}"

    return sorted(chapters, key=lambda c: c["chapter_number"])


def _detect_page_offset(doc: Any, chapters: List[Dict[str, Any]]) -> int:
    """
    Detect offset between printed book page numbers and 0-indexed PDF pages.
    Example: if book page 1 is PDF page 6 (index 5), offset is 5.
    """
    if not chapters:
        return 0
    first_ch = chapters[0]
    first_printed = first_ch.get("printed_start_page", 0) or 1
    first_title_words = [w.lower() for w in first_ch["title"].split() if len(w) > 3]

    scan_limit = min(len(doc), 30)
    for idx in range(scan_limit):
        txt = (doc[idx].get_text("text", sort=True) or "").lower()
        if "contents" in txt and idx < 8:
            continue
        has_unit = bool(re.search(rf"\b(?:unit|chapter)\s+{first_ch['chapter_number']}\b", txt))
        has_title = bool(first_title_words and all(w in txt for w in first_title_words[:2]))
        if has_unit and has_title:
            return max(0, idx - (first_printed - 1))

    # Secondary check: look for standalone page number '1' after page index 1
    for idx in range(1, min(len(doc), 20)):
        lines = [ln.strip() for ln in (doc[idx].get_text("text", sort=True) or "").splitlines() if ln.strip()]
        if lines and lines[-1] == str(first_printed):
            return max(0, idx - (first_printed - 1))

    return 0


def parse_toc_from_pdf(
    pdf_path: str | Path,
    custom_tesseract_path: str = "",
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Locate and parse the Table of Contents inside `pdf_path`.
    Returns (chapters_list, total_pdf_pages).
    """
    if fitz is None:
        raise RuntimeError("PyMuPDF (pymupdf) is required to read PDF files.")

    doc = fitz.open(str(pdf_path))
    total_pages = len(doc)
    chapters: List[Dict[str, Any]] = []

    try:
        # 1. Try scanning the first 15 pages for a CONTENTS page using embedded text
        toc_pages_text: List[str] = []
        scan_pages = min(total_pages, 15)
        for pno in range(scan_pages):
            txt = doc[pno].get_text("text", sort=True) or ""
            if re.search(r"\b(?:table\s+of\s+)?contents\b", txt, re.IGNORECASE):
                toc_pages_text.append(txt)
                if pno + 1 < total_pages:
                    toc_pages_text.append(doc[pno + 1].get_text("text", sort=True) or "")
                break

        if toc_pages_text:
            chapters = parse_toc_from_text("\n".join(toc_pages_text))

        # 2. If not found via embedded text, try OCR on first 10 pages if available
        if not chapters:
            ocr_ok, _ = is_ocr_available(custom_tesseract_path)
            if ocr_ok:
                for pno in range(min(total_pages, 10)):
                    ocr_txt = ocr_pdf_page(doc[pno], dpi=200)
                    if re.search(r"\b(?:table\s+of\s+)?contents\b", ocr_txt, re.IGNORECASE):
                        next_ocr = ocr_pdf_page(doc[pno + 1], dpi=200) if pno + 1 < total_pages else ""
                        chapters = parse_toc_from_text(ocr_txt + "\n" + next_ocr)
                        if chapters:
                            break

        # 3. Fallback to PDF bookmarks / outline if present
        if not chapters:
            outline = doc.get_toc() or []
            seen = set()
            for level, title, page_1based in outline:
                if level == 1:
                    m = re.match(r"^(?:chapter|unit)?\s*(\d{1,2})\s*[:.\-]?\s*(.+)$", title.strip(), re.IGNORECASE)
                    if m:
                        num = int(m.group(1))
                        if num not in seen:
                            seen.add(num)
                            chapters.append(
                                {
                                    "chapter_number": num,
                                    "title": m.group(2).strip(),
                                    "page_range": str(page_1based),
                                    "printed_start_page": page_1based,
                                    "printed_end_page": 0,
                                    "subtopics": [],
                                }
                            )

        # Compute 0-indexed PDF start & end pages
        if chapters:
            offset = _detect_page_offset(doc, chapters)
            for idx, ch in enumerate(chapters):
                ps = ch.get("printed_start_page", 0)
                pe = ch.get("printed_end_page", 0)
                if ps > 0:
                    pdf_start = max(0, (ps - 1) + offset)
                    if pe >= ps:
                        pdf_end = min(total_pages - 1, (pe - 1) + offset)
                    elif idx + 1 < len(chapters) and chapters[idx + 1].get("printed_start_page", 0) > ps:
                        pdf_end = min(
                            total_pages - 1,
                            (chapters[idx + 1]["printed_start_page"] - 2) + offset,
                        )
                    else:
                        pdf_end = min(total_pages - 1, pdf_start + 30)
                else:
                    # Even split fallback if no page numbers in TOC
                    span = max(1, total_pages // max(len(chapters), 1))
                    pdf_start = idx * span
                    pdf_end = min(total_pages - 1, (idx + 1) * span - 1)

                ch["pdf_start_page"] = pdf_start
                ch["pdf_end_page"] = pdf_end
    finally:
        doc.close()

    return chapters, total_pages


def _extract_subtopics_from_chapter_text(chapter_num: int, text: str) -> List[str]:
    """Find numbered sub-topics like '1.1 Overview of Computer Systems' inside chapter text."""
    subtopics: List[str] = []
    seen = set()
    pattern = re.compile(rf"^({chapter_num}\.\d+(?:\.\d+)?\s+[A-Z][^\n]{{3,85}})$", re.MULTILINE)
    for m in pattern.finditer(text):
        line = _clean_line(m.group(1))
        # Avoid capturing long sentences or figure/table captions
        if line.endswith(".") or line.lower().startswith(("table ", "figure ", "fig ")):
            continue
        key = line.lower()
        if key not in seen:
            seen.add(key)
            subtopics.append(line)
    return subtopics[:40]


def _extract_summary_and_key_points(
    chapter_title: str,
    full_text: str,
    subtopics: List[str],
    slos: List[str],
) -> Tuple[str, List[str]]:
    """
    Extract the chapter's Summary section & Key Points from the book text.
    If the PDF doesn't have an explicit readable Summary section yet, builds helpful
    key points from extracted sub-topics, SLOs, and opening paragraphs.
    """
    summary_text = ""
    key_points: List[str] = []

    # Try locating explicit Summary / Key Points block before Exercise / Activities
    m = re.search(
        r"(?:^|\n)\s*(?:chapter\s+)?summary\s*\n(.*?)(?:\n\s*(?:exercise|review\s+questions|activities|multiple\s+choice)\b|\Z)",
        full_text,
        re.IGNORECASE | re.DOTALL,
    )
    if m:
        candidate = m.group(1).strip()
        # Clean page numbers and running headers
        cleaned_lines = []
        for ln in candidate.splitlines():
            s = ln.strip()
            if not s or re.fullmatch(r"\d{1,4}", s):
                continue
            if re.match(r"^(?:unit|chapter)\s+\d+\s*:", s, re.IGNORECASE):
                continue
            cleaned_lines.append(s)
        joined = "\n".join(cleaned_lines).strip()
        if len(joined) >= 40:
            summary_text = joined

    if summary_text:
        # Split bullet points or sentences into key points
        for ln in summary_text.splitlines():
            cleaned = re.sub(r"^[•\-\*\d+\.)\s]+", "", ln).strip()
            if len(cleaned) >= 20:
                key_points.append(cleaned)
        if len(key_points) <= 1:
            # Split by sentences
            sentences = re.split(r"(?<=[.!?])\s+", summary_text)
            key_points = [s.strip() for s in sentences if len(s.strip()) >= 25][:12]

    if not summary_text:
        # Build graceful fallback summary from available text / sub-topics / SLOs
        intro_paras = [
            p.strip()
            for p in full_text.split("\n\n")
            if len(p.strip()) > 80 and "student learning outcomes" not in p.lower()
        ]
        if intro_paras:
            summary_text = re.sub(r"\s+", " ", intro_paras[0])[:600]
        elif subtopics:
            summary_text = (
                f"This chapter ({chapter_title}) covers: "
                + ", ".join(re.sub(r"^\d+(?:\.\d+)*\s*", "", s) for s in subtopics[:8])
                + "."
            )
        else:
            summary_text = (
                f"Chapter loaded from Table of Contents: {chapter_title}. "
                "Run OCR (with Tesseract-OCR installed) to extract full scanned textbook text, "
                "summaries, SLOs, and end-of-chapter exercises."
            )

    if not key_points:
        if subtopics:
            key_points.extend([f"Topic: {st}" for st in subtopics[:10]])
        if slos:
            key_points.extend([f"SLO: {s}" for s in slos[:6]])

    return summary_text, key_points[:15]


def _extract_exercise_section(full_text: str) -> str:
    """Locate the Exercise / Review Questions section of a chapter."""
    m = re.search(
        r"(?:^|\n)\s*(?:exercise|review\s+questions|chapter\s+exercise)\s*\n(.*?)(?:\n\s*(?:activities|lab\s+activities|unit\s+\d+\s*:.*chapter\s+\d+)\b|\Z)",
        full_text,
        re.IGNORECASE | re.DOTALL,
    )
    if m:
        return m.group(1).strip()
    return ""


def extract_chapter_content(
    pdf_path: str | Path,
    chapter: Dict[str, Any],
    use_ocr: bool = True,
    custom_tesseract_path: str = "",
    progress_cb: ProgressCallback = None,
) -> Dict[str, Any]:
    """
    Extract full text (with OCR fallback if scanned), sub-topics, SLOs, summary,
    key points, keywords, and book exercise questions for a single chapter.
    """
    ch_num = int(chapter["chapter_number"])
    pdf_start = int(chapter.get("pdf_start_page", 0))
    pdf_end = int(chapter.get("pdf_end_page", pdf_start))

    pages_text, ocr_ready, ocr_count = extract_pdf_pages(
        pdf_path=pdf_path,
        start_page=pdf_start,
        end_page=pdf_end,
        use_ocr=use_ocr,
        custom_tesseract_path=custom_tesseract_path,
        progress_cb=progress_cb,
    )
    full_text = "\n\n".join(pages_text)

    # Merge any TOC subtopics with subtopics discovered inside pages
    found_subtopics = _extract_subtopics_from_chapter_text(ch_num, full_text)
    merged_subtopics = list(chapter.get("subtopics", []))
    seen_st = {s.lower() for s in merged_subtopics}
    for st in found_subtopics:
        if st.lower() not in seen_st:
            merged_subtopics.append(st)
            seen_st.add(st.lower())

    # Extract SLOs primarily from the first 3 pages of the chapter
    opening_text = "\n\n".join(pages_text[:3])
    slos = extract_slos_from_text(opening_text)

    # Extract Summary & Key Points
    summary, key_points = _extract_summary_and_key_points(
        chapter_title=chapter["title"],
        full_text=full_text,
        subtopics=merged_subtopics,
        slos=slos,
    )

    # Extract Book Exercise Questions
    exercise_text = _extract_exercise_section(full_text)
    exercises = parse_questions_from_text(
        exercise_text,
        paper_name=f"Book Exercise (Ch. {ch_num})",
        year="2026",
        source_type="book_exercise",
        source_url=str(pdf_path),
    )

    # Top domain keywords for chapter matching
    tok_counts = Counter(tokenize(f"{chapter['title']} {' '.join(merged_subtopics)} {full_text[:25000]}"))
    top_keywords = [w for w, _ in tok_counts.most_common(35)]

    return {
        "summary": summary,
        "key_points": key_points,
        "slos": slos,
        "subtopics": merged_subtopics,
        "keywords": top_keywords,
        "raw_text": full_text,
        "ocr_completed": bool(ocr_ready and (ocr_count > 0 or len(full_text.strip()) > 600)),
        "exercises": exercises,
        "ocr_available": ocr_ready,
        "pages_ocrd": ocr_count,
    }
