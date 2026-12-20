"""
exporter.py
Generates custom Test Papers, Chapter Exercise Handouts, and Answer Keys matching the
EXACT official BIEK 2027 Question Paper format:
  - Header Box: Institute, Intermediate Examination, Teacher Name, Paper Title, Marks & Time.
  - Sheet 1 (Subjective - Max. Marks: 60 | Time: 2 hours 40 minutes):
      SECTION 'B' (SHORT-ANSWER QUESTIONS) Marks: 30
        2. i) .. v) with OR alternatives, vi) .. x) single parts (all 10 parts compulsory, 3 marks each)
      SECTION 'C' (DETAILED-ANSWER QUESTIONS) Marks: 30
        Note: Answer any Three questions. 3. (with OR alternative), 4., 5., 6., 7. (10 marks each)
  - Sheet 2 (Objective - Max. Marks: 15 | Time: 20 minutes):
      SECTION 'A' (MULTIPLE CHOICE QUESTIONS - M.C.Qs.) Marks: 15
        NOTE i..v + 1. Choose the correct answer: 1) .. 15) with A) B) C) D)
  - Sheet 3: Rich Answer Key & Solutions supporting Markdown Comparison Tables,
    3D Vector/PNG Diagrams ([Diagram:key]), ### Headings, 5-point Short answers,
    and Code blocks across HTML, Word (.docx), and PDF (.pdf).
"""

from __future__ import annotations

import html
import io
import random
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import app_config  # noqa: F401
from diagram_renderer import render_diagram_png, render_diagram_svg
from question_parser import are_same_concept_questions

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None  # type: ignore[assignment]

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
except ImportError:
    Document = None  # type: ignore[assignment]

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        Image as RLImage,
        KeepInFrame,
        PageBreak,
        Paragraph,
        Preformatted,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
except ImportError:
    SimpleDocTemplate = None  # type: ignore[assignment]

ROMAN_NUMS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]
_PDF_FONTS_INITIALIZED: Optional[Tuple[str, str, str, bool]] = None


def _pick_tiered(
    primary_pool: List[Dict[str, Any]],
    secondary_pool: List[Dict[str, Any]],
    global_pool: List[Dict[str, Any]],
    needed: int,
    shuffle: bool = True,
    used_texts: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Pick `needed` unique-concept questions preferring selected topics -> selected chapters -> full book."""
    pools = [list(primary_pool), list(secondary_pool), list(global_pool)]

    def source_balanced_order(pool: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for q in pool:
            groups.setdefault(str(q.get("question_source") or "all"), []).append(q)
        if shuffle:
            for group in groups.values():
                random.shuffle(group)
        labels = list(groups)
        if shuffle:
            random.shuffle(labels)
        ordered: List[Dict[str, Any]] = []
        while any(groups[label] for label in labels):
            for label in labels:
                if groups[label]:
                    ordered.append(groups[label].pop(0))
        return ordered

    pools = [source_balanced_order(pool) for pool in pools]

    picked: List[Dict[str, Any]] = []
    prior_texts: List[str] = used_texts if used_texts is not None else []
    seen = {re.sub(r"\s+", " ", text.strip().casefold()) for text in prior_texts if text and text.strip()}
    for pool in pools:
        for q in pool:
            raw_text = str(q.get("question_text") or "").strip()
            key = re.sub(r"\s+", " ", raw_text.casefold())
            if not key or key in seen:
                continue
            if any(are_same_concept_questions(raw_text, prev) for prev in prior_texts):
                continue
            seen.add(key)
            prior_texts.append(raw_text)
            picked.append(q)
            if len(picked) >= needed:
                return picked
    return picked


def build_test_paper(
    selected_questions: List[Dict[str, Any]],
    chapter_questions: Optional[List[Dict[str, Any]]] = None,
    fallback_questions: Optional[List[Dict[str, Any]]] = None,
    title: str = "COMPUTER SCIENCE PAPER – I",
    institute: str = "SIR WAJID GROUP COACHING",
    teacher_name: str = "",
    shuffle: bool = True,
    num_mcqs: int = 15,
    marks_mcq: int = 1,
    num_short: int = 10,
    marks_short: int = 3,
    num_long: int = 5,
    marks_long: int = 10,
    excluded_questions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build a complete 75-mark paper matching the official BIEK 2027 layout without repeating concepts."""
    ch_pool = chapter_questions or selected_questions
    gl_pool = fallback_questions or ch_pool
    paper_used_texts: List[str] = [str(t) for t in (excluded_questions or []) if str(t).strip()]

    def by_type(pool: List[Dict[str, Any]], qtype: str) -> List[Dict[str, Any]]:
        return [
            q
            for q in pool
            if q["question_type"] == qtype
            and not q["question_text"].lower().startswith("fill in the blanks")
        ]

    # Pick Section C (Long), then Section B (Short), then Section A (MCQ) sharing paper_used_texts
    # so the same underlying concept never appears twice inside one test paper.
    long_pool = _pick_tiered(
        by_type(selected_questions, "Long"),
        by_type(ch_pool, "Long"),
        by_type(gl_pool, "Long"),
        num_long + 1,
        shuffle,
        used_texts=paper_used_texts,
    )
    long_items: List[Dict[str, Any]] = []
    for idx in range(min(num_long, len(long_pool))):
        main_q = long_pool[idx]
        or_q = long_pool[num_long] if idx == 0 and len(long_pool) > num_long else None
        long_items.append({"qnum": 3 + idx, "main": main_q, "or_alt": or_q})

    short_pool = _pick_tiered(
        by_type(selected_questions, "Short"),
        by_type(ch_pool, "Short"),
        by_type(gl_pool, "Short"),
        num_short + 5,
        shuffle,
        used_texts=paper_used_texts,
    )
    short_parts: List[Dict[str, Any]] = []
    for idx in range(min(num_short, len(short_pool))):
        main_q = short_pool[idx]
        or_q = short_pool[num_short + idx] if idx < 5 and (num_short + idx) < len(short_pool) else None
        short_parts.append(
            {
                "roman": ROMAN_NUMS[idx] if idx < len(ROMAN_NUMS) else str(idx + 1),
                "main": main_q,
                "or_alt": or_q,
            }
        )

    mcqs = _pick_tiered(
        by_type(selected_questions, "MCQ"),
        by_type(ch_pool, "MCQ"),
        by_type(gl_pool, "MCQ"),
        num_mcqs,
        shuffle,
        used_texts=paper_used_texts,
    )

    sec_a_marks = len(mcqs) * marks_mcq
    sec_b_marks = len(short_parts) * marks_short
    sec_c_marks = min(3, len(long_items)) * marks_long
    subjective_marks = sec_b_marks + sec_c_marks
    total_marks = sec_a_marks + subjective_marks

    answer_key: List[Dict[str, str]] = []
    for idx, q in enumerate(mcqs, start=1):
        ans = q.get("answer_text") or q.get("answer_or_code") or "Solution has not been generated yet."
        answer_key.append({"section": "Section A (MCQ)", "num": f"1.{idx})", "answer": ans})

    for sp in short_parts:
        m = sp["main"]
        ans = m.get("answer_text") or m.get("answer_or_code") or "Solution has not been generated yet."
        answer_key.append({"section": "Section B", "num": f"2.{sp['roman']})", "answer": ans})
        if sp["or_alt"]:
            o = sp["or_alt"]
            o_ans = o.get("answer_text") or o.get("answer_or_code") or "Solution has not been generated yet."
            answer_key.append({"section": "Section B (OR)", "num": f"2.{sp['roman']}) OR", "answer": o_ans})

    for li in long_items:
        m = li["main"]
        ans = m.get("answer_text") or m.get("answer_or_code") or "Solution has not been generated yet."
        answer_key.append({"section": "Section C", "num": f"Q.{li['qnum']}", "answer": ans})
        if li["or_alt"]:
            o = li["or_alt"]
            o_ans = o.get("answer_text") or o.get("answer_or_code") or "Solution has not been generated yet."
            answer_key.append({"section": "Section C (OR)", "num": f"Q.{li['qnum']} OR", "answer": o_ans})

    return {
        "title": title.strip() or "COMPUTER SCIENCE PAPER – I",
        "institute": institute.strip() or "SIR WAJID GROUP COACHING",
        "teacher_name": teacher_name.strip(),
        "date_str": date.today().strftime("%d %B %Y"),
        "sec_a_marks": sec_a_marks,
        "sec_b_marks": sec_b_marks,
        "sec_c_marks": sec_c_marks,
        "subjective_marks": subjective_marks,
        "total_marks": total_marks,
        "mcqs": mcqs,
        "short_parts": short_parts,
        "long_items": long_items,
        "answer_key": answer_key,
    }


# ----------------------------------------------------------------------
# Rich Solution Parser ([Diagram:id], Markdown Tables, ### Headings, Code)
# ----------------------------------------------------------------------

def _logic_circuit_diagram_id(diagram: str) -> Optional[str]:
    """Map common ASCII logic-circuit sketches to proper gate-symbol diagrams."""
    source = diagram.lower().replace(" ", "")
    compact = re.sub(r"[^a-z0-9'+]", "", source)
    if "nand" in source and "a" in source and "b" in source:
        return "nand_gate"
    if "c" in source and "or" in source:
        if "a'" in compact or "a’" in source or "|>o" in source:
            return "circuit_apb_plus_c"
        if "and" in source:
            return "circuit_ab_plus_c"
    return None

def _is_pipe_table_line(stripped: str) -> bool:
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2


def _is_divider_row(cells: List[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", c.strip()) is not None for c in cells if c.strip() != "")


def _split_pipe_row(stripped: str) -> List[str]:
    return [c.strip() for c in stripped.strip("|").split("|")]


def _parse_rich_blocks(text: str) -> List[Tuple[str, Any]]:
    """
    Parse structured solution text into ordered blocks:
      ('heading', str),
      ('diagram_id', str),
      ('diagram', str),
      ('table', {'headers': List[str], 'rows': List[List[str]]}),
      ('code', str),
      ('text', str).
    """
    if not text or not text.strip():
        return []

    blocks: List[Tuple[str, Any]] = []
    # Match either [Diagram:key] OR [Diagram]...[/Diagram]
    diag_re = re.compile(
        r"\[Diagram:([A-Za-z0-9_]+)\]|\[Diagram\]\s*(.*?)\s*\[/Diagram\]",
        re.DOTALL | re.IGNORECASE,
    )
    pos = 0
    segments: List[Tuple[str, str]] = []
    for m in diag_re.finditer(text):
        if m.start() > pos:
            segments.append(("body", text[pos : m.start()]))
        if m.group(1):
            segments.append(("diagram_id", m.group(1).strip()))
        else:
            segments.append(("diagram", m.group(2) or ""))
        pos = m.end()
    if pos < len(text):
        segments.append(("body", text[pos:]))

    for seg_type, seg_txt in segments:
        if seg_type == "diagram_id":
            blocks.append(("diagram_id", seg_txt))
            continue
        if seg_type == "diagram":
            if seg_txt.strip():
                diagram_id = _logic_circuit_diagram_id(seg_txt)
                blocks.append(("diagram_id", diagram_id) if diagram_id else ("diagram", seg_txt.rstrip()))
            continue

        code_buf: List[str] = []
        table_buf: List[List[str]] = []
        in_fence = False

        def flush_code() -> None:
            nonlocal code_buf
            if code_buf:
                blocks.append(("code", "\n".join(code_buf)))
                code_buf = []

        def flush_table() -> None:
            nonlocal table_buf
            if not table_buf:
                return
            cleaned_rows = [r for r in table_buf if not _is_divider_row(r)]
            if cleaned_rows:
                headers = cleaned_rows[0]
                rows = cleaned_rows[1:]
                # Pad/normalize column counts safely
                ncols = len(headers)
                norm_rows = [
                    (r + [""] * max(0, ncols - len(r)))[:ncols] for r in rows
                ]
                blocks.append(("table", {"headers": headers, "rows": norm_rows}))
            table_buf = []

        clean_seg = re.sub(
            r"(?:#{1,3}\s*(?:Answer|Solution)\b[:\s]*){2,}",
            "### Answer\n\n",
            seg_txt,
            flags=re.IGNORECASE,
        )
        # AI-generated answers sometimes flatten a complete Markdown table to
        # one line, separating rows with "| |". Restore those row breaks before
        # parsing so HTML, Word, and PDF exports all render a real table.
        normalized_seg = re.sub(r"\|\s+\|", "|\n|", clean_seg)
        for raw_line in normalized_seg.splitlines():
            stripped = raw_line.strip()
            inline_fence = re.fullmatch(r"```[a-zA-Z]*\s+(.*?)\s*```", stripped)
            if inline_fence:
                flush_table()
                flush_code()
                code_line = inline_fence.group(1).strip()
                if code_line:
                    blocks.append(("code", code_line))
                continue
            if stripped.startswith("```"):
                flush_table()
                if in_fence:
                    flush_code()
                    in_fence = False
                else:
                    flush_code()
                    after = re.sub(r"^```[a-zA-Z]*\s*", "", stripped).strip()
                    if after.endswith("```"):
                        after = after[:-3].strip()
                        if after:
                            blocks.append(("code", after))
                    else:
                        in_fence = True
                        if after:
                            code_buf.append(after)
                continue
            if in_fence:
                code_buf.append(raw_line.rstrip())
                continue
            if not stripped:
                flush_code()
                flush_table()
                continue
            if _is_pipe_table_line(stripped):
                flush_code()
                table_buf.append(_split_pipe_row(stripped))
                continue
            flush_table()
            if stripped.startswith("###"):
                flush_code()
                heading_txt = stripped.lstrip("#").strip()
                if blocks and blocks[-1] == ("heading", heading_txt):
                    continue
                blocks.append(("heading", heading_txt))
            elif raw_line.startswith("  ") or stripped.startswith("# "):
                code_buf.append(raw_line.rstrip())
            else:
                flush_code()
                cleaned_line = re.sub(r"```\s*(?:pyhton|python|py)?", "", stripped, flags=re.IGNORECASE).strip()
                if cleaned_line:
                    blocks.append(("text", cleaned_line))

        flush_code()
        flush_table()

    return blocks


def _render_rich_answer_html(text: str) -> str:
    """Render headings, comparison tables, 3D SVG diagrams, code, and text into HTML."""
    blocks = _parse_rich_blocks(text)
    if not blocks:
        return "<span class='muted'>Solution has not been generated yet.</span>"

    out: List[str] = ["<div class='rich-sol'>"]
    def _pdf_rich_inline(raw_txt: str) -> str:
        safe = html.escape(_pdf_safe(raw_txt, has_unicode))
        safe = re.sub(r"`([^`]+)`", lambda m: f"<font face='{mono_style.fontName}'>{m.group(1)}</font>", safe)
        safe = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", safe)
        return safe

    for btype, val in blocks:
        if btype == "heading":
            out.append(
                f"<div style='font-weight:700;color:#0c4a6e;margin:8px 0 3px;font-size:14px;'>"
                f"{html.escape(str(val))}</div>"
            )
        elif btype == "diagram_id":
            svg_markup = render_diagram_svg(str(val))
            out.append(f"<div style='margin:8px 0;'>{svg_markup}</div>")
        elif btype == "diagram":
            out.append(
                "<div style='margin:6px 0 8px;'>"
                "<div style='font-size:12px;font-weight:700;color:#0369a1;margin-bottom:2px;'>Diagram:</div>"
                f"<pre style='background:#f0f9ff;border:1.5px solid #38bdf8;border-radius:8px;padding:10px;"
                f"overflow-x:auto;font-family:Consolas,monospace;font-size:12.5px;line-height:1.35;color:#0c4a6e;'>"
                f"{html.escape(str(val))}</pre></div>"
            )
        elif btype == "table":
            headers = val["headers"]
            rows = val["rows"]
            th_html = "".join(
                f"<th style='background:#e0f2fe;color:#0c4a6e;border:1px solid #93c5fd;padding:6px 9px;text-align:left;'>{html.escape(h)}</th>"
                for h in headers
            )
            body_html = "".join(
                "<tr>"
                + "".join(
                    f"<td style='border:1px solid #bfdbfe;padding:6px 9px;vertical-align:top;'>{html.escape(c)}</td>"
                    for c in row
                )
                + "</tr>"
                for row in rows
            )
            out.append(
                "<div style='width:100%;overflow-x:auto;'><table style='border-collapse:collapse;width:100%;table-layout:fixed;margin:7px 0;font-size:13px;background:#ffffff;'>"
                f"<thead><tr>{th_html}</tr></thead><tbody>{body_html}</tbody></table></div>"
            )
        elif btype == "code":
            out.append(
                "<div style='border:1px solid #4f46e5;border-radius:10px;overflow:hidden;margin:7px 0;background:#0f172a;'>"
                "<div style='background:#1e293b;color:#38bdf8;font-family:Consolas,monospace;font-size:11px;font-weight:700;letter-spacing:0.06em;padding:4px 10px;border-bottom:1px solid #334155;'>PYTHON CODE</div>"
                f"<pre style='background:#0f172a;color:#f0f9ff;padding:9px 11px;"
                f"overflow-x:auto;font-family:Consolas,monospace;font-size:12.5px;line-height:1.4;margin:0;'>"
                f"{html.escape(str(val))}</pre></div>"
            )
        else:
            esc_line = html.escape(str(val))
            esc_line = re.sub(r"`([^`]+)`", r"<code style='font-family:Consolas,monospace;background:#eef2ff;color:#4338ca;padding:1px 4px;border-radius:4px;'>\1</code>", esc_line)
            esc_line = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc_line)
            out.append(f"<div style='margin:2px 0;'>{esc_line}</div>")
    out.append("</div>")
    return "\n".join(out)


# ----------------------------------------------------------------------
# HTML Preview
# ----------------------------------------------------------------------

def _biek_header_html(paper: Dict[str, Any], max_marks: int, time_str: str) -> str:
    teacher_line = ""
    tname = paper.get("teacher_name", "").strip()
    if tname:
        teacher_line = (
            f'<div style="margin:5px 0;font-weight:700;font-size:14px;color:#0c4a6e;">'
            f"Teacher: {html.escape(tname)}</div>"
        )
    return f"""
    <div style="border:2px dashed #0284c7; padding:12px 16px; border-radius:8px; margin-bottom:14px; background:#f8fbff;">
      <div style="text-align:center;">
        <div style="font-size:19px; font-weight:800; text-decoration:underline; letter-spacing:0.4px;">
          {html.escape(paper['institute'])}
        </div>
        {teacher_line}
        <div style="font-size:15px; font-weight:700; text-decoration:underline; margin-top:2px;">
          INTERMEDIATE EXAMINATION
        </div>
        <div style="font-size:17px; font-weight:800; text-decoration:underline; margin-top:4px;">
          {html.escape(paper['title'])}
        </div>
        <div style="font-size:14px; font-weight:700;">(Science General Group)</div>
      </div>
      <div style="display:flex; justify-content:space-between; font-weight:700; margin-top:6px; font-size:14px;">
        <span>Max. Marks: {max_marks}</span>
        <span>Time: {html.escape(time_str)}</span>
      </div>
    </div>
    """


def render_test_preview_html(paper: Dict[str, Any], include_key: bool = False) -> str:
    """Render HTML preview matching the exact two-part BIEK 2027 board paper layout."""
    if include_key:
        tname = paper.get("teacher_name", "").strip()
        teacher_sub = f"<div style='text-align:center;color:#0369a1;font-weight:600;margin-bottom:4px;'>Teacher: {html.escape(tname)}</div>" if tname else ""
        parts = [
            f"<h2 style='text-align:center;margin-bottom:4px;color:#0c4a6e;'>{html.escape(paper['institute'])}</h2>",
            teacher_sub,
            f"<h3 style='text-align:center;margin-top:0;color:#0369a1;'>Answer Key &amp; Solutions — {html.escape(paper['title'])}</h3><hr>",
        ]
        for row in paper["answer_key"]:
            parts.append(
                f"<div style='margin:10px 0 12px;padding:10px 12px;background:#f8fbff;border:1px solid #bfdbfe;border-radius:8px;'>"
                f"<div style='font-weight:800;color:#0c4a6e;margin-bottom:4px;'>"
                f"[{html.escape(row['section'])}] {html.escape(row['num'])}</div>"
                f"{_render_rich_answer_html(row['answer'])}</div>"
            )
        return "\n".join(parts)

    parts: List[str] = []
    if paper["mcqs"]:
        parts.append(_biek_header_html(paper, paper["sec_a_marks"], "20 minutes"))
        parts.append(
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin:8px 0 6px;'>"
            f"<span></span>"
            f"<div style='text-align:center;font-weight:800;text-decoration:underline;'>SECTION ‘A’<br/>(MULTIPLE CHOICE QUESTIONS) – (M.C.Qs.)</div>"
            f"<span style='font-weight:800;'>Marks : {paper['sec_a_marks']}</span></div>"
        )
        parts.append(
            "<div style='font-size:13.5px;margin-bottom:10px;'>"
            "<b><u>NOTE:</u></b><br/>"
            "<div style='margin-left:28px;'>"
            "i) This section consists of 15 part questions and all are to be answered. Each part question carries 1 mark.<br/>"
            "ii) This Section ‘A’ of Multiple Choice Question (MCQs) must be solved on the <b>MCQs/OMR sheet</b> enclosed on the last page of provided <b>E-Sheet &amp; OMR</b> (Examination Copy).<br/>"
            "iii) The correct answer bubble must be filled on MCQs / OMR sheet.<br/>"
            "iv) Use only blue / black ball point on MCQs / OMR sheet.<br/>"
            "v) Avoid pencil / White-o pen / correction pen / ink remover / gel pen and ink pen to solve the question on MCQs / OMR sheet."
            "</div></div>"
        )
        parts.append("<p><b>1. Choose the correct answer for each from the given options:</b></p>")
        for idx, q in enumerate(paper["mcqs"], start=1):
            parts.append(f"<div style='margin:6px 0 2px 18px;'><b>{idx})</b> &nbsp; {html.escape(q['question_text'])}</div>")
            if q.get("options"):
                opts_html = "".join(
                    f"<span style='display:inline-block;min-width:190px;margin-right:12px;'><b>{chr(65 + i)})</b> &nbsp; {html.escape(opt)}</span>"
                    for i, opt in enumerate(q["options"])
                )
                parts.append(f"<div style='margin:2px 0 8px 46px;'>{opts_html}</div>")
        parts.append("<p style='text-align:center;margin:14px 0;'>----------------xxxxxxxxxx----------------</p>")


    parts.append("<hr style='border:none;border-top:2px dashed #0284c7;margin:18px 0;break-before:page;page-break-before:always;'/>")
    parts.append(_biek_header_html(paper, paper["subjective_marks"], "2 hours 40 minutes"))

    if paper["short_parts"]:
        parts.append(
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin:8px 0 4px;'>"
            f"<span></span>"
            f"<div style='text-align:center;font-weight:800;text-decoration:underline;'>SECTION ‘B’<br/>(SHORT-ANSWER QUESTIONS)</div>"
            f"<span style='font-weight:800;'>Marks: {paper['sec_b_marks']}</span></div>"
        )
        parts.append(
            "<p><b><u>Note:</u></b> &nbsp; Answer <b>All</b> part questions from this section. All part questions carry equal marks.</p>"
        )
        for idx, sp in enumerate(paper["short_parts"]):
            prefix = "<b>2.</b> &nbsp;&nbsp; " if idx == 0 else "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
            parts.append(
                f"<div style='margin:6px 0;'><span style='display:inline-block;min-width:75px;'>{prefix}<b>{sp['roman']})</b></span> "
                f"{html.escape(sp['main']['question_text'])}</div>"
            )
            if sp.get("or_alt"):
                parts.append("<div style='margin:2px 0 2px 135px;font-weight:800;'>OR</div>")
                parts.append(
                    f"<div style='margin:2px 0 8px 79px;'>{html.escape(sp['or_alt']['question_text'])}</div>"
                )

    if paper["long_items"]:
        parts.append(
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin:16px 0 4px;'>"
            f"<span></span>"
            f"<div style='text-align:center;font-weight:800;text-decoration:underline;'>SECTION ‘C’<br/>(DETAILED-ANSWER QUESTIONS)</div>"
            f"<span style='font-weight:800;'>Marks: {paper['sec_c_marks']}</span></div>"
        )
        parts.append(
            "<p><b><u>Note:</u></b> &nbsp; Answer any <b>Three</b> questions from this section. All questions carry equal marks.</p>"
        )
        for li in paper["long_items"]:
            parts.append(
                f"<div style='margin:8px 0 4px;'><b>{li['qnum']}.</b> &nbsp;&nbsp; {html.escape(li['main']['question_text'])}</div>"
            )
            if li.get("or_alt"):
                parts.append("<div style='margin:2px 0 2px 100px;font-weight:800;'>OR</div>")
                parts.append(
                    f"<div style='margin:2px 0 8px 34px;'>{html.escape(li['or_alt']['question_text'])}</div>"
                )

    parts.append("<p style='text-align:center;margin:16px 0;'>----------------xxxxxxxxxx----------------</p>")

    return "\n".join(parts)


# ----------------------------------------------------------------------
# Word (.docx) Export Helpers & Builders
# ----------------------------------------------------------------------

def _docx_set_shading_and_border(paragraph: Any, fill_hex: str = "EFF6FF", border_hex: str = "7DD3FC") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    p_pr.append(shd)

    p_bdr = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "6")
        b.set(qn("w:space"), "4")
        b.set(qn("w:color"), border_hex)
        p_bdr.append(b)
    p_pr.append(p_bdr)


def _docx_set_cell_shading(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _docx_render_rich_solution(doc: Any, text: str, left_indent: float = 0.28) -> None:
    blocks = _parse_rich_blocks(text)
    if not blocks:
        p = doc.add_paragraph("Solution has not been generated yet.")
        p.paragraph_format.left_indent = Inches(left_indent)
        return

    def _pdf_rich_inline(raw_txt: str) -> str:
        safe = html.escape(_pdf_safe(raw_txt, has_unicode))
        safe = re.sub(r"`([^`]+)`", lambda m: f"<font face='{mono_style.fontName}'>{m.group(1)}</font>", safe)
        safe = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", safe)
        return safe

    for btype, val in blocks:
        if btype == "heading":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(left_indent)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(str(val))
            r.bold = True
            r.font.size = Pt(10.5)
            r.font.color.rgb = RGBColor(0x03, 0x69, 0xA1)
        elif btype == "diagram_id":
            png_bytes = render_diagram_png(str(val))
            if png_bytes:
                ip = doc.add_paragraph()
                ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
                ip.paragraph_format.space_before = Pt(4)
                ip.paragraph_format.space_after = Pt(5)
                ip.add_run().add_picture(io.BytesIO(png_bytes), width=Inches(5.6))
        elif btype == "diagram":
            dp = doc.add_paragraph()
            dp.paragraph_format.left_indent = Inches(left_indent + 0.08)
            dp.paragraph_format.space_after = Pt(4)
            _docx_set_shading_and_border(dp, fill_hex="F0F9FF", border_hex="38BDF8")
            dr = dp.add_run(str(val))
            dr.font.name = "Courier New"
            dr.font.size = Pt(8.5)
            dr.font.color.rgb = RGBColor(0x0C, 0x4A, 0x6E)
        elif btype == "table":
            headers = val["headers"]
            rows = val["rows"]
            tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
            tbl.style = "Table Grid"
            for ci, htxt in enumerate(headers):
                cell = tbl.cell(0, ci)
                _docx_set_cell_shading(cell, "E0F2FE")
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_after = Pt(2)
                cr = cp.add_run(htxt)
                cr.bold = True
                cr.font.size = Pt(9.5)
                cr.font.color.rgb = RGBColor(0x0C, 0x4A, 0x6E)
            for ri, row in enumerate(rows, start=1):
                for ci, ctxt in enumerate(row):
                    cell = tbl.cell(ri, ci)
                    if ri % 2 == 0:
                        _docx_set_cell_shading(cell, "F8FBFF")
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_after = Pt(2)
                    cr = cp.add_run(ctxt)
                    cr.font.size = Pt(9.2)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif btype == "code":
            cp = doc.add_paragraph()
            cp.paragraph_format.left_indent = Inches(left_indent + 0.08)
            cp.paragraph_format.space_after = Pt(3)
            _docx_set_shading_and_border(cp, fill_hex="F8FAFC", border_hex="CBD5E1")
            cr = cp.add_run(str(val))
            cr.font.name = "Courier New"
            cr.font.size = Pt(8.5)
        else:
            tp = doc.add_paragraph(str(val))
            tp.paragraph_format.left_indent = Inches(left_indent)
            tp.paragraph_format.space_after = Pt(2)
            tp.paragraph_format.space_before = Pt(0)


def _docx_add_header_box(doc: Any, paper: Dict[str, Any], max_marks: int, time_str: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.autofit = True
    cell = tbl.cell(0, 0)
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "dashed")
        b.set(qn("w:sz"), "12")
        b.set(qn("w:space"), "0")
        b.set(qn("w:color"), "0284C7")
        borders.append(b)
    tc_pr.append(borders)

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    lines_spec: List[Tuple[str, float, bool]] = [
        (paper["institute"] + "\n", 14, True),
    ]
    tname = paper.get("teacher_name", "").strip()
    if tname:
        lines_spec.append((f"Teacher: {tname}\n", 10.5, False))
    lines_spec.append(("INTERMEDIATE EXAMINATION\n", 11, True))
    lines_spec.append((paper["title"] + "\n", 12, True))
    lines_spec.append(("(Science General Group)\n", 10, False))

    for txt, sz, underline in lines_spec:
        r = p.add_run(txt)
        r.bold = True
        r.underline = underline
        r.font.size = Pt(sz)

    meta = cell.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    mr = meta.add_run(f"Max. Marks: {max_marks}                    Time: {time_str}")
    mr.bold = True
    mr.font.size = Pt(10.5)


def export_test_to_docx(paper: Dict[str, Any], output_path: str | Path, include_key: bool = True) -> Path:
    """Export Paper (Objective Page 1, Subjective Page 2, optional Key Page 3) to Word (.docx)."""
    if Document is None:
        raise RuntimeError("python-docx is required to export Word documents.")

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(10.5)

    # Page 1: Objective (original page 2)
    if paper["mcqs"]:
        _docx_add_header_box(doc, paper, paper["sec_a_marks"], "20 minutes")
        ah = doc.add_paragraph()
        ah.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = ah.add_run(f"SECTION ‘A’ (MULTIPLE CHOICE QUESTIONS) – (M.C.Qs.)          Marks: {paper['sec_a_marks']}")
        r.bold = True
        r.underline = True

        for note_line in [
            "NOTE: i) This section consists of 15 part questions and all are to be answered. Each part question carries 1 mark.",
            "ii) This Section ‘A’ of Multiple Choice Question (MCQs) must be solved on the MCQs/OMR sheet.",
            "iii) Use only blue / black ball point on MCQs / OMR sheet.",
        ]:
            np = doc.add_paragraph(note_line)
            np.paragraph_format.space_after = Pt(1)

        ch_p = doc.add_paragraph()
        ch_p.add_run("1. Choose the correct answer for each from the given options:").bold = True
        for idx, q in enumerate(paper["mcqs"], start=1):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            p.paragraph_format.space_after = Pt(1)
            p.add_run(f"{idx})  ").bold = True
            p.add_run(q["question_text"])
            if q.get("options"):
                opt_p = doc.add_paragraph(
                    "      ".join(f"{chr(65 + i)}) {opt}" for i, opt in enumerate(q["options"]))
                )
                opt_p.paragraph_format.left_indent = Inches(0.5)
                opt_p.paragraph_format.space_after = Pt(4)


    # Page 2: Subjective (original page 1)
    doc.add_page_break()
    _docx_add_header_box(doc, paper, paper["subjective_marks"], "2 hours 40 minutes")

    if paper["short_parts"]:
        sh = doc.add_paragraph()
        sh.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = sh.add_run(f"SECTION ‘B’ (SHORT-ANSWER QUESTIONS)          Marks: {paper['sec_b_marks']}")
        r.bold = True
        r.underline = True

        note_b = doc.add_paragraph()
        note_b.add_run("Note: ").bold = True
        note_b.add_run("Answer All part questions from this section. All part questions carry equal marks.")

        for idx, sp in enumerate(paper["short_parts"]):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.left_indent = Inches(0.45)
            lead = "2.   " if idx == 0 else "     "
            p.add_run(f"{lead}{sp['roman']})   ").bold = True
            p.add_run(sp["main"]["question_text"])
            if sp.get("or_alt"):
                orp = doc.add_paragraph()
                orp.paragraph_format.left_indent = Inches(1.2)
                orp.paragraph_format.space_after = Pt(2)
                orp.add_run("OR").bold = True
                ap = doc.add_paragraph()
                ap.paragraph_format.left_indent = Inches(0.75)
                ap.paragraph_format.space_after = Pt(4)
                ap.add_run(sp["or_alt"]["question_text"])

    if paper["long_items"]:
        lh = doc.add_paragraph()
        lh.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = lh.add_run(f"SECTION ‘C’ (DETAILED-ANSWER QUESTIONS)          Marks: {paper['sec_c_marks']}")
        r.bold = True
        r.underline = True

        note_c = doc.add_paragraph()
        note_c.add_run("Note: ").bold = True
        note_c.add_run("Answer any Three questions from this section. All questions carry equal marks.")

        for li in paper["long_items"]:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            p.add_run(f"{li['qnum']}.   ").bold = True
            p.add_run(li["main"]["question_text"])
            if li.get("or_alt"):
                orp = doc.add_paragraph()
                orp.paragraph_format.left_indent = Inches(1.0)
                orp.paragraph_format.space_after = Pt(2)
                orp.add_run("OR").bold = True
                ap = doc.add_paragraph()
                ap.paragraph_format.left_indent = Inches(0.35)
                ap.paragraph_format.space_after = Pt(5)
                ap.add_run(li["or_alt"]["question_text"])

    end_p = doc.add_paragraph("----------------xxxxxxxxxx----------------")
    end_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Sheet 3: Answer Key & Solutions
    if include_key:
        doc.add_page_break()
        key_h = doc.add_heading("Answer Key & Solutions", level=1)
        key_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for row in paper["answer_key"]:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(f"[{row['section']}] {row['num']}")
            run.bold = True
            run.font.color.rgb = RGBColor(0x0C, 0x4A, 0x6E)
            _docx_render_rich_solution(doc, row["answer"], left_indent=0.25)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return out


def export_question_bank_to_docx(
    title: str,
    questions: List[Dict[str, Any]],
    output_path: str | Path,
    chapter_info: Optional[Dict[str, Any]] = None,
) -> Path:
    """Export a Chapter's Exercise Questions & Solutions to Word (.docx)."""
    if Document is None:
        raise RuntimeError("python-docx is required to export Word documents.")

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    doc.add_heading(title, level=1)
    if chapter_info:
        meta = doc.add_paragraph(f"Sindh Textbook Board (New Book) | Pages: {chapter_info.get('page_range', '')}")
        meta.paragraph_format.space_after = Pt(6)

    if not questions:
        doc.add_paragraph("No exercise questions loaded yet for this chapter.")

    for qtype, heading in (
        ("MCQ", "1. Encircle the Correct Answer (MCQs)"),
        ("Short", "2. Fill in the Blanks & Short Descriptive Questions"),
        ("Long", "3. Detailed Answer Questions"),
    ):
        subset = [q for q in questions if q["question_type"] == qtype]
        if not subset:
            continue
        doc.add_heading(f"{heading} ({len(subset)})", level=2)
        for idx, q in enumerate(subset, start=1):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.space_after = Pt(2)
            p.add_run(f"{idx}. ").bold = True
            p.add_run(q["question_text"])
            if q.get("options"):
                opt_p = doc.add_paragraph(
                    "    ".join(f"({chr(97 + i)}) {opt}" for i, opt in enumerate(q["options"]))
                )
                opt_p.paragraph_format.left_indent = Inches(0.3)
                opt_p.paragraph_format.space_after = Pt(2)
            if q.get("answer_text"):
                sol_hdr = doc.add_paragraph()
                sol_hdr.paragraph_format.left_indent = Inches(0.25)
                sol_hdr.paragraph_format.space_after = Pt(1)
                sr = sol_hdr.add_run("Solution:")
                sr.bold = True
                sr.font.color.rgb = RGBColor(0x02, 0x84, 0xC7)
                _docx_render_rich_solution(doc, q["answer_text"], left_indent=0.35)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return out


# ----------------------------------------------------------------------
# PDF (.pdf) Font Registration & Rich Rendering Helpers
# ----------------------------------------------------------------------

def _register_pdf_fonts() -> Tuple[str, str, str, bool]:
    global _PDF_FONTS_INITIALIZED
    if _PDF_FONTS_INITIALIZED is not None:
        return _PDF_FONTS_INITIALIZED

    sans_candidates = [Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("C:/Windows/Fonts/arial.ttf")]
    bold_candidates = [Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")]
    mono_candidates = [Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"), Path("C:/Windows/Fonts/cour.ttf")]
    sans = next((p for p in sans_candidates if p.is_file()), None)
    bold = next((p for p in bold_candidates if p.is_file()), None)
    mono = next((p for p in mono_candidates if p.is_file()), None)

    if sans and bold and mono:
        try:
            pdfmetrics.registerFont(TTFont("XI_Sans", str(sans)))
            pdfmetrics.registerFont(TTFont("XI_SansBold", str(bold)))
            pdfmetrics.registerFont(TTFont("XI_Mono", str(mono)))
            pdfmetrics.registerFontFamily(
                "XI_Sans",
                normal="XI_Sans",
                bold="XI_SansBold",
                italic="XI_Sans",
                boldItalic="XI_SansBold",
            )
            _PDF_FONTS_INITIALIZED = ("XI_Sans", "XI_SansBold", "XI_Mono", True)
            return _PDF_FONTS_INITIALIZED
        except Exception:
            pass

    _PDF_FONTS_INITIALIZED = ("Helvetica", "Helvetica-Bold", "Courier", False)
    return _PDF_FONTS_INITIALIZED


def _pdf_safe(txt: str, has_unicode: bool) -> str:
    if has_unicode:
        return txt
    replacements = (
        ("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"'),
        ("–", "-"), ("—", "-"), ("·", "*"), ("⊕", "XOR"),
        ("≠", "!="), ("≤", "<="), ("≥", ">="), ("Σ", "Sum"),
        ("×", "x"), ("•", "-"), ("→", "->"),
    )
    out = txt
    for bad, good in replacements:
        out = out.replace(bad, good)
    return out.encode("latin-1", "replace").decode("latin-1")


def _pdf_render_rich_solution(
    story: List[Any],
    text: str,
    body_style: Any,
    subhead_style: Any,
    mono_style: Any,
    diag_label_style: Any,
    has_unicode: bool,
) -> None:
    blocks = _parse_rich_blocks(text)
    if not blocks:
        story.append(Paragraph("Solution has not been generated yet.", body_style))
        return

    cell_hdr_style = ParagraphStyle("TblHdr", parent=body_style, leftIndent=0, fontName=subhead_style.fontName, fontSize=8.8, leading=11.5, textColor=colors.HexColor("#0C4A6E"))
    cell_txt_style = ParagraphStyle("TblTxt", parent=body_style, leftIndent=0, fontSize=8.5, leading=11.5, textColor=colors.HexColor("#0F172A"))
    code_hdr_style = ParagraphStyle("CodeHdr", parent=body_style, leftIndent=0, fontName=subhead_style.fontName, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#38BDF8"))
    code_box_style = ParagraphStyle("CodeBox", parent=mono_style, textColor=colors.HexColor("#F8FAFC"), leading=10.0)

    def _pdf_rich_inline(raw_txt: str) -> str:
        safe = html.escape(_pdf_safe(raw_txt, has_unicode))
        safe = re.sub(r"`([^`]+)`", lambda m: f"<font face='{mono_style.fontName}'>{m.group(1)}</font>", safe)
        safe = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", safe)
        return safe

    for btype, val in blocks:
        if btype == "heading":
            if str(val).strip().lower() in ("answer", "solution"):
                continue
            story.append(Paragraph(f"<b>{html.escape(_pdf_safe(str(val), has_unicode))}</b>", subhead_style))
        elif btype == "diagram_id":
            png_bytes = render_diagram_png(str(val))
            if png_bytes:
                target_w = 5.9 * inch
                if PILImage is not None:
                    with PILImage.open(io.BytesIO(png_bytes)) as pim:
                        pw, ph = pim.size
                    target_h = target_w * (ph / max(pw, 1))
                else:
                    target_h = 2.0 * inch
                img = RLImage(io.BytesIO(png_bytes), width=target_w, height=target_h)
                img.hAlign = "CENTER"
                story.append(Spacer(1, 3))
                story.append(img)
                story.append(Spacer(1, 5))
        elif btype == "diagram":
            safe_val = _pdf_safe(str(val), has_unicode)
            story.append(Paragraph("<b>Diagram:</b>", diag_label_style))
            tbl = Table([[Preformatted(safe_val, mono_style)]], colWidths=[6.35 * inch])
            tbl.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#38BDF8")),
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0F9FF")),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(tbl)
            story.append(Spacer(1, 4))
        elif btype == "table":
            headers = val["headers"]
            rows = val["rows"]
            ncols = max(len(headers), 1)
            total_w = 6.35 * inch
            if ncols == 3:
                col_widths = [1.45 * inch, 2.45 * inch, 2.45 * inch]
            elif ncols == 2:
                col_widths = [2.15 * inch, 4.20 * inch]
            else:
                col_widths = [total_w / ncols] * ncols

            tdata = [
                [Paragraph(_pdf_rich_inline(h), cell_hdr_style) for h in headers]
            ]
            for r in rows:
                tdata.append(
                    [Paragraph(_pdf_rich_inline(c), cell_txt_style) for c in r]
                )
            tbl = Table(tdata, colWidths=col_widths, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0F2FE")),
                        ("GRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#7DD3FC")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(Spacer(1, 3))
            story.append(tbl)
            story.append(Spacer(1, 5))
        elif btype == "code":
            safe_val = _pdf_safe(str(val), has_unicode)
            tbl = Table(
                [
                    [Paragraph("<b>PYTHON CODE</b>", code_hdr_style)],
                    [Preformatted(safe_val, code_box_style)],
                ],
                colWidths=[6.35 * inch],
            )
            tbl.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#4F46E5")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#0F172A")),
                        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#334155")),
                        ("TOPPADDING", (0, 0), (-1, 0), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, 0), 3),
                        ("TOPPADDING", (0, 1), (-1, 1), 6),
                        ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(tbl)
            story.append(Spacer(1, 4))
        else:
            story.append(Paragraph(_pdf_rich_inline(str(val)), body_style))


def _pdf_header_box(paper: Dict[str, Any], max_marks: int, time_str: str, styles: Any, font_name: str, has_unicode: bool) -> Any:
    hdr_style = ParagraphStyle("BiekH", parent=styles["Normal"], fontName=font_name, alignment=1, fontSize=10.5, leading=14)
    inst = html.escape(_pdf_safe(paper["institute"], has_unicode))
    ttl = html.escape(_pdf_safe(paper["title"], has_unicode))
    t_str = html.escape(_pdf_safe(time_str, has_unicode))
    tname = paper.get("teacher_name", "").strip()
    teacher_part = f"<b>Teacher: {html.escape(_pdf_safe(tname, has_unicode))}</b><br/>" if tname else ""
    text = (
        f"<b><u><font size=12>{inst}</font></u></b><br/>"
        f"{teacher_part}"
        f"<b><u>INTERMEDIATE EXAMINATION</u></b><br/>"
        f"<b><u><font size=11>{ttl}</font></u></b><br/>"
        f"<b>(Science General Group)</b>"
    )
    meta_left = Paragraph(f"<b>Max. Marks: {max_marks}</b>", ParagraphStyle("MetaLeft", parent=hdr_style, alignment=0))
    meta_right = Paragraph(f"<b>Time: {t_str}</b>", ParagraphStyle("MetaRight", parent=hdr_style, alignment=2))
    meta = Table([[meta_left, meta_right]], colWidths=[3.25 * inch, 3.25 * inch])
    meta.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    tbl = Table([[[Paragraph(text, hdr_style), meta]]], colWidths=[6.8 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor("#0284C7")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FBFF")),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tbl


def _pdf_section_heading(title: str, marks: int, style: Any) -> Any:
    title_p = Paragraph(f"<b><u>{html.escape(title)}</u></b>", style)
    marks_p = Paragraph(f"<b>Marks: {marks}</b>", ParagraphStyle("MarksRight", parent=style, alignment=2))
    row = Table([["", title_p, marks_p]], colWidths=[0.8 * inch, 4.8 * inch, 1.2 * inch])
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return row


def _pdf_question_row(label: str, question: str, label_style: Any, body_style: Any) -> Any:
    row = Table(
        [[Paragraph(f"<b>{html.escape(label)}</b>", label_style), Paragraph(question, body_style)]],
        colWidths=[0.48 * inch, 6.32 * inch],
    )
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return row


def _pdf_or_row(text: str, body_style: Any) -> Any:
    or_p = Paragraph("<b>OR</b>", ParagraphStyle("OrCentered", parent=body_style, alignment=1, spaceBefore=0, spaceAfter=0))
    alt_p = Paragraph(text, body_style)
    row = Table([["", or_p], ["", alt_p]], colWidths=[0.48 * inch, 6.32 * inch])
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return row


def _draw_branding_footer(canvas: Any, doc: Any, *, sans_f: str, bold_f: str) -> None:
    """Render clean branded footer at the bottom of every exported PDF page."""
    canvas.saveState()
    left_x = 0.65 * inch
    right_x = A4[0] - 0.65 * inch
    line_y = 0.54 * inch
    center_x = A4[0] / 2.0

    # Soft full-width rule with centered indigo/cyan accent bar
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.6)
    canvas.line(left_x, line_y, right_x, line_y)
    canvas.setStrokeColor(colors.HexColor("#4F46E5"))
    canvas.setLineWidth(1.6)
    canvas.line(center_x - 0.75 * inch, line_y, center_x + 0.75 * inch, line_y)

    canvas.setFont(bold_f, 9.0)
    canvas.setFillColor(colors.HexColor("#1E1B4B"))
    canvas.drawCentredString(center_x, 0.37 * inch, "Sir Muhammad Arham")

    canvas.setFont(sans_f, 8.2)
    canvas.setFillColor(colors.HexColor("#0369A1"))
    canvas.drawCentredString(center_x, 0.23 * inch, "Sir Wajid Group Coaching")

    canvas.setFont(sans_f, 7.6)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawRightString(right_x, 0.29 * inch, f"Page {doc.page}")
    canvas.restoreState()


def export_test_to_pdf(paper: Dict[str, Any], output_path: str | Path) -> Path:
    """Export questions only: Section A on page 1, Sections B/C on page 2."""
    if SimpleDocTemplate is None:
        raise RuntimeError("reportlab is required to export PDF documents.")

    sans_f, bold_f, mono_f, has_u = _register_pdf_fonts()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(str(out), pagesize=A4, topMargin=0.48 * inch, bottomMargin=0.72 * inch)
    styles = getSampleStyleSheet()

    sec_style = ParagraphStyle("SecC", parent=styles["Normal"], fontName=sans_f, alignment=1, fontSize=10.5, leading=14, spaceBefore=5, spaceAfter=2)
    q_style = ParagraphStyle("QBody", parent=styles["Normal"], fontName=sans_f, fontSize=9.5, leading=12, spaceAfter=1)
    label_style = ParagraphStyle("QuestionLabel", parent=q_style, leftIndent=0, spaceAfter=0)
    option_style = ParagraphStyle("OptionText", parent=q_style, fontSize=8.8, leading=10.5, spaceAfter=0)

    story: List[Any] = []

    if paper["mcqs"]:
        story.append(_pdf_header_box(paper, paper["sec_a_marks"], "20 minutes", styles, sans_f, has_u))
        story.append(Spacer(1, 6))
        sec_a_title = _pdf_safe("SECTION ‘A’ (MULTIPLE CHOICE QUESTIONS) – (M.C.Qs.)", has_u)
        story.append(_pdf_section_heading(sec_a_title, paper["sec_a_marks"], sec_style))
        story.append(
            Paragraph(
                "<b><u>NOTE:</u></b> i) This section consists of 15 part questions and all are to be answered (1 mark each). "
                "ii) Must be solved on the MCQs/OMR sheet using blue/black ball point.",
                q_style,
            )
        )
        story.append(Paragraph("<b>1. Choose the correct answer for each from the given options:</b>", q_style))
        for idx, q in enumerate(paper["mcqs"], start=1):
            mtxt = html.escape(_pdf_safe(q["question_text"], has_u))
            story.append(_pdf_question_row(f"{idx})", mtxt, label_style, q_style))
            if q.get("options"):
                options = [
                    Paragraph(f"<b>{chr(65 + i)})</b> {html.escape(_pdf_safe(o, has_u))}", option_style)
                    for i, o in enumerate(q["options"])
                ]
                option_rows = [options[i:i + 2] for i in range(0, len(options), 2)]
                if option_rows and len(option_rows[-1]) == 1:
                    option_rows[-1].append("")
                opts = Table(option_rows, colWidths=[3.16 * inch, 3.16 * inch])
                opts.setStyle(TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]))
                options_row = Table([["", opts]], colWidths=[0.48 * inch, 6.32 * inch])
                options_row.setStyle(TableStyle([
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                ]))
                story.append(options_row)

    section_a_story = story
    story = []
    story.append(_pdf_header_box(paper, paper["subjective_marks"], "2 hours 40 minutes", styles, sans_f, has_u))
    story.append(Spacer(1, 6))
    if paper["short_parts"]:
        sec_b_title = _pdf_safe("SECTION ‘B’ (SHORT-ANSWER QUESTIONS)", has_u)
        story.append(_pdf_section_heading(sec_b_title, paper["sec_b_marks"], sec_style))
        story.append(
            Paragraph("<b><u>Note:</u></b> Answer <b>All</b> part questions from this section. All part questions carry equal marks.", q_style)
        )
        for idx, sp in enumerate(paper["short_parts"]):
            qtxt = html.escape(_pdf_safe(sp["main"]["question_text"], has_u))
            lead = f"2. {sp['roman']})" if idx == 0 else f"{sp['roman']})"
            story.append(_pdf_question_row(lead, qtxt, label_style, q_style))
            if sp.get("or_alt"):
                otxt = html.escape(_pdf_safe(sp["or_alt"]["question_text"], has_u))
                story.append(_pdf_or_row(otxt, q_style))

    if paper["long_items"]:
        sec_c_title = _pdf_safe("SECTION ‘C’ (DETAILED-ANSWER QUESTIONS)", has_u)
        story.append(_pdf_section_heading(sec_c_title, paper["sec_c_marks"], sec_style))
        story.append(
            Paragraph("<b><u>Note:</u></b> Answer any <b>Three</b> questions from this section. All questions carry equal marks.", q_style)
        )
        for li in paper["long_items"]:
            ltxt = html.escape(_pdf_safe(li["main"]["question_text"], has_u))
            story.append(_pdf_question_row(f"{li['qnum']}.", ltxt, label_style, q_style))
            if li.get("or_alt"):
                otxt = html.escape(_pdf_safe(li["or_alt"]["question_text"], has_u))
                story.append(_pdf_or_row(otxt, q_style))

    story.append(Spacer(1, 8))
    story.append(Paragraph("----------------xxxxxxxxxx----------------", sec_style))

    section_b_story = story
    available_width = A4[0] - pdf.leftMargin - pdf.rightMargin
    available_height = A4[1] - pdf.topMargin - pdf.bottomMargin
    draw_footer = lambda canvas, doc: _draw_branding_footer(canvas, doc, sans_f=sans_f, bold_f=bold_f)
    pdf.build(
        [
            KeepInFrame(available_width, available_height, section_a_story, mode="shrink"),
            PageBreak(),
            KeepInFrame(available_width, available_height, section_b_story, mode="shrink"),
        ],
        onFirstPage=draw_footer,
        onLaterPages=draw_footer,
    )
    return out


def export_question_bank_to_pdf(
    title: str,
    questions: List[Dict[str, Any]],
    output_path: str | Path,
    chapter_info: Optional[Dict[str, Any]] = None,
) -> Path:
    """Export a Chapter's Exercise Questions & rich structured Solutions to PDF."""
    if SimpleDocTemplate is None:
        raise RuntimeError("reportlab is required to export PDF documents.")

    sans_f, bold_f, mono_f, has_u = _register_pdf_fonts()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(str(out), pagesize=A4, topMargin=0.55 * inch, bottomMargin=0.74 * inch)
    styles = getSampleStyleSheet()

    h1_style = ParagraphStyle("H1X", parent=styles["Heading1"], fontName=bold_f, textColor=colors.HexColor("#0C4A6E"), fontSize=14, spaceAfter=4)
    h2_style = ParagraphStyle("H2X", parent=styles["Heading2"], fontName=bold_f, textColor=colors.HexColor("#0284C7"), fontSize=12, spaceBefore=10, spaceAfter=5)
    body_style = ParagraphStyle("BodyX", parent=styles["Normal"], fontName=sans_f, fontSize=9.8, leading=13.8, spaceAfter=3)
    indent_style = ParagraphStyle("IndentX", parent=body_style, leftIndent=18, fontSize=9.3, leading=13, spaceAfter=2)
    sub_style = ParagraphStyle("SubX", parent=indent_style, fontName=bold_f, textColor=colors.HexColor("#0369A1"), spaceBefore=4, spaceAfter=2)
    diag_lbl = ParagraphStyle("DiagLX", parent=indent_style, fontName=bold_f, textColor=colors.HexColor("#0284C7"), fontSize=9, spaceBefore=2, spaceAfter=1)
    mono_style = ParagraphStyle("MonoX", parent=styles["Code"], fontName=mono_f, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#0F172A"))

    story: List[Any] = [Paragraph(html.escape(_pdf_safe(title, has_u)), h1_style)]
    if chapter_info:
        story.append(
            Paragraph(
                html.escape(_pdf_safe(f"Sindh Textbook Board (New Book) | Pages: {chapter_info.get('page_range', '')}", has_u)),
                body_style,
            )
        )
    story.append(Spacer(1, 6))

    if not questions:
        story.append(Paragraph("No exercise questions loaded yet for this chapter.", body_style))

    for qtype, heading in (
        ("MCQ", "1. Encircle the Correct Answer (MCQs)"),
        ("Short", "2. Fill in the Blanks & Short Descriptive Questions"),
        ("Long", "3. Detailed Answer Questions"),
    ):
        subset = [q for q in questions if q["question_type"] == qtype]
        if not subset:
            continue
        story.append(Paragraph(f"{heading} ({len(subset)})", h2_style))
        for idx, q in enumerate(subset, start=1):
            qtxt = html.escape(_pdf_safe(q["question_text"], has_u))
            story.append(Paragraph(f"<b>{idx}.</b> {qtxt}", body_style))
            if q.get("options"):
                opts_line = " &nbsp;&nbsp; ".join(
                    f"({chr(97 + i)}) {html.escape(_pdf_safe(o, has_u))}" for i, o in enumerate(q["options"])
                )
                story.append(Paragraph(opts_line, indent_style))
            if q.get("answer_text"):
                story.append(Paragraph("<b>Solution:</b>", diag_lbl))
                _pdf_render_rich_solution(story, q["answer_text"], indent_style, sub_style, mono_style, diag_lbl, has_u)
            story.append(Spacer(1, 4))

    draw_footer = lambda canvas, doc: _draw_branding_footer(canvas, doc, sans_f=sans_f, bold_f=bold_f)
    pdf.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return out


def export_model_paper_solutions_to_pdf(
    questions: List[Dict[str, Any]], output_path: str | Path
) -> Path:
    """Export model-paper answers with the requested author credit on every page."""
    if SimpleDocTemplate is None:
        raise RuntimeError("reportlab is required to export PDF documents.")

    sans_f, bold_f, mono_f, has_u = _register_pdf_fonts()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(
        str(out), pagesize=A4, topMargin=0.55 * inch, bottomMargin=0.72 * inch,
        leftMargin=0.65 * inch, rightMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ModelSolutionsTitle", parent=styles["Title"], fontName=bold_f,
        fontSize=17, leading=21, textColor=colors.HexColor("#0C4A6E"),
        alignment=1, spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "ModelSolutionsSection", parent=styles["Heading2"], fontName=bold_f,
        fontSize=12, leading=15, textColor=colors.HexColor("#0284C7"),
        spaceBefore=10, spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "ModelSolutionsBody", parent=styles["Normal"], fontName=sans_f,
        fontSize=9.6, leading=13.5, textColor=colors.HexColor("#0F172A"), spaceAfter=4,
    )
    indent_style = ParagraphStyle(
        "ModelSolutionsIndent", parent=body_style, leftIndent=16,
        fontSize=9.1, leading=12.5, textColor=colors.HexColor("#334155"), spaceAfter=3,
    )
    subhead_style = ParagraphStyle(
        "ModelSolutionsSubhead", parent=indent_style, fontName=bold_f,
        textColor=colors.HexColor("#4338CA"), spaceBefore=4, spaceAfter=3,
    )
    diag_label_style = ParagraphStyle(
        "ModelSolutionsDiagramLabel", parent=subhead_style, fontSize=8.8,
        textColor=colors.HexColor("#0369A1"),
    )
    mono_style = ParagraphStyle(
        "ModelSolutionsCode", parent=styles["Code"], fontName=mono_f,
        fontSize=7.4, leading=9.2, textColor=colors.HexColor("#0F172A"),
    )

    story: List[Any] = [
        Paragraph("Class XI Computer Science — Model Paper Solutions", title_style),
        Paragraph(
            "MCQs show the single correct choice. Short answers use concise explanations, "
            "and long answers include structured headings and diagrams where required.",
            body_style,
        ),
        Spacer(1, 5),
    ]
    groups = (
        ("MCQ", "Section A — Multiple Choice Questions"),
        ("Short", "Section B — Short Questions"),
        ("Long", "Section C — Long Questions (10 Marks)"),
    )
    for qtype, heading in groups:
        subset = [q for q in questions if q.get("question_type") == qtype]
        if not subset:
            continue
        story.append(Paragraph(html.escape(_pdf_safe(heading, has_u)), section_style))
        for index, question in enumerate(subset, start=1):
            qtext = html.escape(_pdf_safe(str(question.get("question_text") or ""), has_u))
            mark = int(question.get("marks") or (1 if qtype == "MCQ" else 10 if qtype == "Long" else 3))
            story.append(Paragraph(f"<b>{index}. ({mark} mark{'s' if mark != 1 else ''})</b> {qtext}", body_style))
            if qtype == "MCQ" and question.get("options"):
                for option_index, option in enumerate(question["options"]):
                    story.append(Paragraph(
                        f"({chr(97 + option_index)}) {html.escape(_pdf_safe(str(option), has_u))}",
                        indent_style,
                    ))
            story.append(Paragraph("<b>Solution:</b>", diag_label_style))
            _pdf_render_rich_solution(
                story,
                str(question.get("answer_text") or ""),
                indent_style,
                subhead_style,
                mono_style,
                diag_label_style,
                has_u,
            )
            story.append(Spacer(1, 5))

    draw_footer = lambda canvas, doc: _draw_branding_footer(canvas, doc, sans_f=sans_f, bold_f=bold_f)

    pdf.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return out
