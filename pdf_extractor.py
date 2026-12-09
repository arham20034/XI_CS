"""
pdf_extractor.py
Extracts text from PDFs using PyMuPDF (fitz), with automatic pytesseract OCR fallback
for scanned or image-based pages (such as compressed textbooks or scanned BIEK papers).
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import app_config  # noqa: F401  (ensures .venv site-packages fallback if run outside .venv)

try:
    import pymupdf as fitz  # PyMuPDF
except ImportError:
    try:
        import fitz  # type: ignore[no-redef]
    except ImportError:
        fitz = None  # type: ignore[assignment]

try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]


ProgressCallback = Optional[Callable[[int, int, str], None]]


def find_tesseract_executable(custom_path: str = "") -> Optional[str]:
    """
    Locate tesseract.exe on Windows (or tesseract on Linux/macOS).
    Returns the executable path if found, else None.
    """
    if custom_path and Path(custom_path).is_file():
        return custom_path

    in_path = shutil.which("tesseract")
    if in_path:
        return in_path

    common_windows_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
    ]
    for candidate in common_windows_paths:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def is_ocr_available(custom_tesseract_path: str = "") -> Tuple[bool, str]:
    """Check whether pytesseract + Pillow + Tesseract binary are ready."""
    if pytesseract is None or Image is None:
        return False, "pytesseract or Pillow Python package is not installed."
    exe = find_tesseract_executable(custom_tesseract_path)
    if not exe:
        return (
            False,
            "Tesseract-OCR program was not found on this PC. Install tesseract-ocr "
            "to enable OCR on scanned pages.",
        )
    pytesseract.pytesseract.tesseract_cmd = exe
    return True, exe


def _meaningful_char_count(text: str) -> int:
    """
    Count characters excluding short running headers ('Unit 1: ...') and standalone page numbers.
    This prevents image-based pages with just a header/footer from skipping OCR.
    """
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.fullmatch(r"\d{1,4}", line):
            continue
        if re.match(r"^(unit|chapter)\s+\d+\s*:", line, re.IGNORECASE):
            continue
        if line.lower() in {"summary", "exercise", "activities", "glossary", "teacher guide"}:
            continue
        lines.append(line)
    return len(" ".join(lines))


def ocr_pdf_page(page: Any, dpi: int = 220) -> str:
    """Render a PyMuPDF page to an image and run Tesseract OCR on it."""
    if pytesseract is None or Image is None:
        return ""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    try:
        return pytesseract.image_to_string(img, lang="eng") or ""
    except Exception:
        return ""


def extract_pdf_pages(
    pdf_path: str | Path,
    start_page: int = 0,
    end_page: Optional[int] = None,
    use_ocr: bool = True,
    custom_tesseract_path: str = "",
    min_embedded_chars: int = 90,
    progress_cb: ProgressCallback = None,
) -> Tuple[List[str], bool, int]:
    """
    Extract text for a range of 0-indexed PDF pages.
    Returns (pages_text_list, ocr_was_available, pages_ocrd_count).
    """
    if fitz is None:
        raise RuntimeError("PyMuPDF (pymupdf) is required to read PDF files.")

    ocr_ready, _ = is_ocr_available(custom_tesseract_path)
    should_ocr = use_ocr and ocr_ready

    doc = fitz.open(str(pdf_path))
    total_doc_pages = len(doc)
    start = max(0, start_page)
    end = total_doc_pages - 1 if end_page is None else min(total_doc_pages - 1, end_page)

    pages_text: List[str] = []
    ocr_count = 0
    total_to_process = max(1, end - start + 1)

    try:
        for idx, page_num in enumerate(range(start, end + 1), start=1):
            page = doc[page_num]
            embedded = page.get_text("text", sort=True) or ""
            meaningful_len = _meaningful_char_count(embedded)

            if meaningful_len < min_embedded_chars and should_ocr:
                if progress_cb:
                    progress_cb(
                        idx,
                        total_to_process,
                        f"Running OCR on page {page_num + 1} of {total_doc_pages}...",
                    )
                ocr_text = ocr_pdf_page(page)
                ocr_count += 1
                # Combine header/embedded text with OCR output if embedded had useful header cues
                combined = (embedded.strip() + "\n" + ocr_text.strip()).strip()
                pages_text.append(combined)
            else:
                if progress_cb and (idx == 1 or idx % 5 == 0 or idx == total_to_process):
                    progress_cb(
                        idx,
                        total_to_process,
                        f"Reading page {page_num + 1} of {total_doc_pages}...",
                    )
                pages_text.append(embedded)
    finally:
        doc.close()

    return pages_text, ocr_ready, ocr_count


def extract_full_pdf_text(
    pdf_path: str | Path,
    use_ocr: bool = True,
    custom_tesseract_path: str = "",
    progress_cb: ProgressCallback = None,
) -> Tuple[str, bool, int]:
    """Convenience wrapper returning all pages joined with page markers."""
    pages, ocr_ready, ocr_count = extract_pdf_pages(
        pdf_path=pdf_path,
        use_ocr=use_ocr,
        custom_tesseract_path=custom_tesseract_path,
        progress_cb=progress_cb,
    )
    joined = "\n\n".join(pages)
    return joined, ocr_ready, ocr_count
