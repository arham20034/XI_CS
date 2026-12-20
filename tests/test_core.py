"""
tests/test_core.py
Automated unit & integration tests:
- NEW BOOK / OLD BOOK / UNSURE classifier & manual override persistence
- Automatic TOC parsing (tested on real STBB PDF layout and custom pasted TOCs)
- BIEK 2027 Model Paper parsing (MCQs, Short, Long, Theory vs Coding)
- Practise Questions bank by Chapter -> Topic -> Theory & Coding
- DailyScraperScheduler tracking & logs
- Localhost web server REST API endpoints
"""

from __future__ import annotations

import http.cookiejar
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app_config import AppPaths, load_sources
from auth_manager import totp_code
from book_parser import parse_toc_from_pdf, parse_toc_from_text
from classifier import (
    build_chapter_profiles,
    classify_curriculum_edition,
    match_text_to_chapter,
)
from database import Database
from diagram_renderer import render_diagram_png, render_diagram_svg
from exporter import (
    build_test_paper,
    export_test_to_docx,
    export_test_to_pdf,
    render_test_preview_html,
)
from pdf_extractor import extract_full_pdf_text
from practice_bank import populate_practice_questions_for_chapters
from question_parser import (
    are_same_concept_questions,
    extract_slos_from_text,
    find_duplicate_groups,
    parse_questions_from_text,
    question_matches_search,
)
from scraper import DailyScraperScheduler
from web_server import create_server


class TestCurriculumClassifier(unittest.TestCase):
    def test_new_book_markers(self) -> None:
        label, _reason, yr = classify_curriculum_edition(
            "Computer Science I (New Book) Model Paper 2027 Onward",
            "https://www.biek.edu.pk/ModelPaper/2027/Computer%20Science%20I%20(New%20Book)%20Model%20Paper%202027%20Onward.pdf",
        )
        self.assertEqual(label, "NEW BOOK")
        self.assertEqual(yr, "2027")

    def test_old_book_markers(self) -> None:
        label, _, _ = classify_curriculum_edition(
            "Computer Science I (Old Book) Model Paper 2024"
        )
        self.assertEqual(label, "OLD BOOK")

    def test_year_2026_is_old_book(self) -> None:
        label, _, yr = classify_curriculum_edition(
            "Model Question Paper Computer Science XI 2026",
            "https://www.biek.edu.pk/ModelPaper/2026/cs1.pdf",
        )
        self.assertEqual(label, "OLD BOOK")
        self.assertEqual(yr, "2026")

    def test_unsure_markers(self) -> None:
        label, _, _ = classify_curriculum_edition(
            "Computer Science II (New Book) Model Paper 2027 Onward"
        )
        self.assertEqual(label, "UNSURE")


class TestBookAndModelPaperParsers(unittest.TestCase):
    def test_real_book_pdf_toc(self) -> None:
        book_pdf = ROOT / "Computer 11th Complete_compressed.pdf"
        if not book_pdf.exists():
            self.skipTest("Book PDF not present")
        chapters, _ = parse_toc_from_pdf(book_pdf)
        self.assertEqual(len(chapters), 6)
        self.assertEqual(chapters[0]["title"], "Computer Systems")
        self.assertEqual(chapters[2]["title"], "Programming Fundamentals")
        self.assertEqual(chapters[5]["title"], "Digital Literacy")

    def test_real_biek_2027_model_paper_pdf(self) -> None:
        mp_pdf = ROOT / "Computer Science I (New Book) Model Paper 2027 Onward.pdf"
        if not mp_pdf.exists():
            self.skipTest("Model Paper PDF not present")
        txt, _, _ = extract_full_pdf_text(mp_pdf, use_ocr=False)
        qs = parse_questions_from_text(
            txt, paper_name="BIEK Model Paper 2027 Onwards", year="2027"
        )
        self.assertEqual(len(qs), 36)
        self.assertEqual(sum(1 for q in qs if q["question_type"] == "MCQ"), 15)
        self.assertEqual(sum(1 for q in qs if q["question_type"] == "Short"), 15)
        self.assertEqual(sum(1 for q in qs if q["question_type"] == "Long"), 6)
        self.assertGreater(sum(1 for q in qs if q["category"] == "Coding"), 5)
        self.assertGreater(sum(1 for q in qs if q["category"] == "Theory"), 20)

    def test_pasted_single_line_toc(self) -> None:
        pasted = """
        Chapter 1: Computer Systems 1-70
        1.1 Overview of Computer Systems
        Chapter 2: Computational Thinking & Algorithm 71-90
        """
        chapters = parse_toc_from_text(pasted)
        self.assertEqual(len(chapters), 2)
        self.assertEqual(len(chapters[0]["subtopics"]), 1)

    def test_slo_and_dedup(self) -> None:
        txt = """
        Student Learning Outcomes:
        - Define computer hardware and software components.
        - Convert decimal numbers into binary and hexadecimal equivalents.
        """
        self.assertEqual(len(extract_slos_from_text(txt)), 2)

        q1 = {"id": 1, "question_type": "Short", "question_text": "Define ALU."}
        q2 = {"id": 2, "question_type": "Short", "question_text": "1. Define ALU"}
        self.assertEqual(len(find_duplicate_groups([q1, q2])), 1)

    def test_concept_deduplication_in_test_paper(self) -> None:
        self.assertTrue(
            are_same_concept_questions(
                "what is difference between for anf while loop",
                "what is the difference between for anf while loop",
            )
        )
        self.assertTrue(
            are_same_concept_questions(
                "What is the difference between for loop and a while loop in Python?",
                "What is the difference between a for loop and a while loop?",
            )
        )
        self.assertFalse(
            are_same_concept_questions(
                "Create a truth table for Y = A · B · C + A' · B.",
                "Draw the truth table for the expression: Y = A' · B + C",
            )
        )
        self.assertFalse(
            are_same_concept_questions(
                "Define pattern recognition.",
                "Give one real-life example of Abstraction and one of Pattern Recognition.",
            )
        )

        # Build a synthetic pool where the loop question appears in 3 rewordings + fallback Short/Long/MCQ
        pool = [
            {"question_type": "MCQ", "question_text": f"Distinct MCQ topic {i}?", "options": ["A", "B", "C", "D"], "answer_text": "(a) A"}
            for i in range(1, 18)
        ] + [
            {"question_type": "Short", "question_text": "what is difference between for anf while loop", "answer_text": "A1"},
            {"question_type": "Short", "question_text": "what is the difference between for anf while loop", "answer_text": "A2"},
            {"question_type": "Short", "question_text": "What is the difference between a for loop and a while loop?", "answer_text": "A3"},
        ] + [
            {"question_type": "Short", "question_text": f"Distinct Short computer architecture question {i}?", "answer_text": "S"}
            for i in range(1, 20)
        ] + [
            {"question_type": "Long", "question_text": "Differentiate between qualitative and quantitative data.", "answer_text": "L1"},
            {"question_type": "Short", "question_text": "Describe the difference between qualitative and quantitative data with suitable examples.", "answer_text": "S_dup"},
        ] + [
            {"question_type": "Long", "question_text": f"Distinct Long database normalization essay {i}?", "answer_text": "L"}
            for i in range(1, 8)
        ]
        for _ in range(10):
            paper = build_test_paper(pool, shuffle=True)
            self.assertEqual(paper["total_marks"], 75)
            paper_texts = (
                [m["question_text"] for m in paper["mcqs"]]
                + [sp["main"]["question_text"] for sp in paper["short_parts"]]
                + [sp["or_alt"]["question_text"] for sp in paper["short_parts"] if sp["or_alt"]]
                + [li["main"]["question_text"] for li in paper["long_items"]]
                + [li["or_alt"]["question_text"] for li in paper["long_items"] if li["or_alt"]]
            )
            loop_hits = [t for t in paper_texts if "loop" in t.lower()]
            self.assertLessEqual(len(loop_hits), 1, f"Loop concept appeared twice: {loop_hits}")
            qual_hits = [t for t in paper_texts if "qualitative" in t.lower()]
            self.assertLessEqual(len(qual_hits), 1, f"Qualitative/quantitative repeated across sections: {qual_hits}")
            for i in range(len(paper_texts)):
                for j in range(i + 1, len(paper_texts)):
                    self.assertFalse(
                        are_same_concept_questions(paper_texts[i], paper_texts[j]),
                        f"Same concept repeated: {paper_texts[i]!r} vs {paper_texts[j]!r}",
                    )

    def test_word_and_consecutive_phrase_search(self) -> None:
        q_for_loop = "What is the difference between for loop and a while loop in Python?"
        q_for_and = "What is the difference between for and while loop?"
        q_separated = "Write a Python program for students and teachers."
        q_info = "A primary source of information is:"

        # "for" matches standalone word "for", never substring inside "information"
        self.assertTrue(question_matches_search(q_for_loop, "for"))
        self.assertTrue(question_matches_search(q_for_and, "for"))
        self.assertFalse(question_matches_search(q_info, "for"))

        # "for and" matches consecutive words ("for and"), never separated ("for ... and")
        self.assertTrue(question_matches_search(q_for_and, "for and"))
        self.assertFalse(question_matches_search(q_separated, "for and"))
        self.assertFalse(question_matches_search(q_for_loop, "for and"))
        self.assertTrue(question_matches_search("What is\nfor\nand while?", "FOR   and"))


class TestPracticeBankSchedulerAndLocalhostAPI(unittest.TestCase):
    def test_end_to_end_features_and_http_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            paths = AppPaths(base_dir=tmp_dir)
            sources = load_sources(paths)
            enabled = [s for s in sources["sources"] if s.get("enabled")]
            self.assertEqual(len(enabled), 1)
            self.assertIn("biek.edu.pk", enabled[0]["base_url"])

            db = Database(paths.db_path)
            try:
                db.replace_chapters_from_book(
                    [
                        {"chapter_number": 1, "title": "Computer Systems", "page_range": "01 - 70", "pdf_start_page": 5, "pdf_end_page": 74},
                        {"chapter_number": 2, "title": "Computational Thinking & Algorithm", "page_range": "71 - 90", "pdf_start_page": 75, "pdf_end_page": 94},
                        {"chapter_number": 3, "title": "Programming Fundamentals", "page_range": "91 - 138", "pdf_start_page": 95, "pdf_end_page": 142},
                        {"chapter_number": 4, "title": "Data and Analysis", "page_range": "139 - 173", "pdf_start_page": 143, "pdf_end_page": 177},
                        {"chapter_number": 5, "title": "Application of Computer Science", "page_range": "174 - 193", "pdf_start_page": 178, "pdf_end_page": 197},
                        {"chapter_number": 6, "title": "Digital Literacy", "page_range": "194 - 213", "pdf_start_page": 198, "pdf_end_page": 217},
                    ]
                )
                added = populate_practice_questions_for_chapters(db)
                self.assertGreater(added, 50)

                # Every chapter and every topic must contain MCQ, Short, and Long practice questions
                topics_by_ch = db.get_practice_topics_by_chapter()
                self.assertEqual(len(topics_by_ch), 6)
                for ch_item in topics_by_ch:
                    ch_num = ch_item["chapter_number"]
                    topic_list = ch_item["topics"]
                    self.assertGreater(len(topic_list), 0, f"Chapter {ch_num} has no topics")
                    for t_entry in topic_list:
                        t_name = t_entry["topic_name"]
                        t_qs = db.get_practice_questions(chapter_number=ch_num, topic_name=t_name)
                        q_types = {q["question_type"] for q in t_qs}
                        self.assertIn("MCQ", q_types, f"Missing MCQ in Ch {ch_num} topic {t_name}")
                        self.assertIn("Short", q_types, f"Missing Short in Ch {ch_num} topic {t_name}")
                        self.assertIn("Long", q_types, f"Missing Long in Ch {ch_num} topic {t_name}")

                # Test 2026 & Old Book removal + permanent delete via BIEK API
                id_2026, _ = db.upsert_biek_item({
                    "source_id": "biek_official",
                    "source_name": "BIEK",
                    "title": "Computer Science XI Examination 2026 Notice",
                    "url": "https://www.biek.edu.pk/2026/notice.pdf",
                    "category": "Notice & Circular",
                    "detected_year": "2026",
                    "auto_label": "OLD BOOK",
                    "label_reason": "Year 2026",
                })
                self.assertGreater(id_2026, 0)
                keep_url = "https://www.biek.edu.pk/2027/model_cs1.pdf"
                id_2027, _ = db.upsert_biek_item({
                    "source_id": "biek_official",
                    "source_name": "BIEK",
                    "title": "Computer Science I (New Book) Model Paper 2027 Onward",
                    "url": keep_url,
                    "category": "Model Paper",
                    "detected_year": "2027",
                    "auto_label": "NEW BOOK",
                    "label_reason": "New Book 2027",
                })
                self.assertGreater(id_2027, 0)
                db.reclassify_and_clean_biek_items()
                visible_biek = db.get_biek_items(include_old=False)
                self.assertEqual([x["id"] for x in visible_biek], [id_2027])

                # DailyScraperScheduler metadata & log
                sched = DailyScraperScheduler(paths, db)
                self.assertTrue(sched._is_due())
                db.add_scrape_log("daily_auto", "ok", 10, 1, 5, "Daily check ok")
                self.assertEqual(len(db.get_scrape_logs()), 1)

                # Localhost HTTP server endpoints (bypassing any proxy env + cookie auth)
                server, port, _ctx = create_server(paths, db, port=0)
                t = threading.Thread(target=server.serve_forever, daemon=True)
                t.start()
                jar = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({}),
                    urllib.request.HTTPCookieProcessor(jar),
                )
                base_url = f"http://127.0.0.1:{port}"
                try:
                    # Unauthenticated bootstrap returns 401
                    with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                        opener.open(f"{base_url}/api/bootstrap")
                    self.assertEqual(ctx_err.exception.code, 401)

                    # Sign in as default admin (admin / admin)
                    login_req = urllib.request.Request(
                        f"{base_url}/api/auth/login",
                        data=json.dumps({"username": "admin", "password": "admin"}).encode("utf-8"),
                        method="POST",
                        headers={"Content-Type": "application/json"},
                    )
                    with opener.open(login_req) as r:
                        login_res = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(login_res["ok"])
                        self.assertEqual(login_res["user"]["role"], "admin")

                    with opener.open(f"{base_url}/api/bootstrap") as r:
                        boot = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(len(boot["chapters"]), 6)

                    # Delete BIEK item permanently via HTTP API & verify it stays dismissed
                    del_req = urllib.request.Request(
                        f"{base_url}/api/biek/{id_2027}/delete",
                        data=b"{}",
                        method="POST",
                        headers={"Content-Type": "application/json"},
                    )
                    with opener.open(del_req) as r:
                        del_res = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(del_res["ok"])
                    with opener.open(f"{base_url}/api/biek") as r:
                        biek_after = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(biek_after["items"], [])
                    re_id, _ = db.upsert_biek_item({
                        "source_id": "biek_official",
                        "source_name": "BIEK",
                        "title": "Computer Science I (New Book) Model Paper 2027 Onward",
                        "url": keep_url,
                        "category": "Model Paper",
                        "detected_year": "2027",
                        "auto_label": "NEW BOOK",
                        "label_reason": "New Book 2027",
                    })
                    self.assertEqual(re_id, 0)

                    # Chapters API returns Exercise questions & solutions only (every chapter Ch 1-6 populated)
                    for ch_obj in boot["chapters"]:
                        with opener.open(f"{base_url}/api/chapters/{ch_obj['id']}") as r:
                            ch_data = json.loads(r.read().decode("utf-8"))
                            self.assertGreaterEqual(len(ch_data["exercises"]), 18)
                            self.assertNotIn("summary", ch_data)
                            self.assertNotIn("biek_questions", ch_data)
                            for ex in ch_data["exercises"]:
                                sol_lines = [ln for ln in (ex.get("answer_text") or "").splitlines() if ln.strip()]
                                if ex["question_type"] == "Short":
                                    self.assertGreaterEqual(len(sol_lines), 5, f"Short answer <5 lines: {ex['question_text']}")
                                elif ex["question_type"] == "Long":
                                    self.assertGreaterEqual(len(sol_lines), 15, f"Long answer <15 lines: {ex['question_text']}")
                                    headings = [ln for ln in sol_lines if ln.strip().startswith("###")]
                                    self.assertGreaterEqual(len(headings), 5, f"Long answer <5 headings: {ex['question_text']}")
                                qlow = ex["question_text"].lower()
                                if any(w in qlow for w in ("draw the logic", "draw the symbol", "with diagram", "logic diagram")):
                                    self.assertTrue(
                                        "[Diagram:" in ex["answer_text"] or "[Diagram]" in ex["answer_text"],
                                        f"Missing diagram: {ex['question_text']}",
                                    )

                    # Verify 3D vector SVG & supersampled PNG diagram rendering + HTTP endpoints
                    self.assertIn("<svg", render_diagram_svg("circuit_ab_plus_c"))
                    self.assertTrue(render_diagram_png("nand_gate").startswith(b"\x89PNG"))
                    with opener.open(f"{base_url}/api/diagram/nand_gate.svg") as r:
                        self.assertIn("<svg", r.read().decode("utf-8"))
                    with opener.open(f"{base_url}/api/diagram/circuit_ab_plus_c.png") as r:
                        self.assertTrue(r.read().startswith(b"\x89PNG"))

                    # Compare/Difference Short & Long solutions must use Markdown comparison tables
                    cmp_qs = [
                        q for q in db.get_practice_questions()
                        if q["question_type"] in ("Short", "Long")
                        and any(k in q["question_text"].lower() for k in ("difference between", "differentiate", "compare "))
                    ]
                    self.assertGreaterEqual(len(cmp_qs), 15)
                    for cq in cmp_qs:
                        self.assertIn("|", cq["answer_or_code"], f"Missing table in comparison answer: {cq['question_text']}")

                    ch1_id = boot["chapters"][0]["id"]

                    # Verify Word & PDF exports for Chapter Exercises (both direct bytes & as_link GET download)
                    for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF")):
                        exp_req = urllib.request.Request(
                            f"{base_url}/api/export/chapter",
                            data=json.dumps({"chapter_id": ch1_id, "format": fmt, "as_link": True}).encode("utf-8"),
                            method="POST",
                            headers={"Content-Type": "application/json"},
                        )
                        with opener.open(exp_req) as r:
                            link_res = json.loads(r.read().decode("utf-8"))
                            self.assertTrue(link_res["ok"])
                            self.assertGreater(link_res["size"], 1000)
                        with opener.open(f"{base_url}{link_res['url']}") as dl:
                            raw_bytes = dl.read()
                            self.assertTrue(raw_bytes.startswith(magic), f"Bad {fmt} magic for chapter export")

                    # Upload PDF to Practise Questions API & confirm Model Paper solutions/diagrams enriched
                    mp_pdf = ROOT / "Computer Science I (New Book) Model Paper 2027 Onward.pdf"
                    if mp_pdf.exists():
                        up_req = urllib.request.Request(
                            f"{base_url}/api/practice/upload-pdf",
                            data=mp_pdf.read_bytes(),
                            method="POST",
                            headers={
                                "Content-Type": "application/pdf",
                                "X-Filename": "Model_Paper_2027.pdf",
                            },
                        )
                        with opener.open(up_req) as r:
                            up_res = json.loads(r.read().decode("utf-8"))
                            self.assertTrue(up_res["ok"])
                            self.assertEqual(up_res["total_extracted"], 36)
                            self.assertGreater(sum(up_res["by_chapter"].values()), 0)
                        mp_loaded = [q for q in db.get_practice_questions() if "Model_Paper_2027" in q["source_ref"]]
                        nand_q = next((q for q in mp_loaded if "nand gate" in q["question_text"].lower()), None)
                        self.assertIsNotNone(nand_q)
                        self.assertTrue("[Diagram:" in nand_q["answer_or_code"] or "[Diagram]" in nand_q["answer_or_code"])

                    # Make a Test API (exact 75-mark BIEK format + Teacher Name, NO Model 2027 legacy line)
                    test_payload = json.dumps({
                        "institute": "SIR WAJID GROUP COACHING",
                        "title": "COMPUTER SCIENCE PAPER – I",
                        "teacher_name": "Sir Muhammad Arham",
                        "chapter_numbers": [1, 2, 3, 4, 5, 6],
                        "topics": [],
                        "shuffle": True,
                    }).encode("utf-8")
                    test_req = urllib.request.Request(
                        f"{base_url}/api/test/generate",
                        data=test_payload,
                        method="POST",
                        headers={"Content-Type": "application/json"},
                    )
                    with opener.open(test_req) as r:
                        test_res = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(test_res["ok"])
                        self.assertEqual(test_res["total_marks"], 75)
                        self.assertIn("SECTION ‘B’", test_res["paper_html"])
                        self.assertIn("SECTION ‘C’", test_res["paper_html"])
                        self.assertIn("SECTION ‘A’", test_res["paper_html"])
                        self.assertIn("OR", test_res["paper_html"])
                        self.assertIn("Teacher: Sir Muhammad Arham", test_res["paper_html"])
                        self.assertNotIn("According to New Book", test_res["paper_html"])
                        self.assertNotIn("MODEL QUESTION PAPER 2027 ONWARDS", test_res["paper_html"])

                    # Verify Word & PDF exports for Generated Test (both as_link GET download and raw bytes)
                    for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF")):
                        texp_req = urllib.request.Request(
                            f"{base_url}/api/export/test",
                            data=json.dumps({
                                "institute": "SIR WAJID GROUP COACHING",
                                "title": "COMPUTER SCIENCE PAPER – I",
                                "teacher_name": "Sir Muhammad Arham",
                                "chapter_numbers": [1, 2, 3],
                                "topics": [],
                                "format": fmt,
                                "as_link": True,
                            }).encode("utf-8"),
                            method="POST",
                            headers={"Content-Type": "application/json"},
                        )
                        with opener.open(texp_req) as r:
                            tlink = json.loads(r.read().decode("utf-8"))
                            self.assertTrue(tlink["ok"])
                        with opener.open(f"{base_url}{tlink['url']}") as dl:
                            self.assertTrue(dl.read().startswith(magic), f"Bad {fmt} magic for test export")

                    # UI checks: Login screen, Generate Paper wording, Announcements, Admin Settings
                    with opener.open(f"{base_url}/") as r:
                        html_body = r.read().decode("utf-8")
                        self.assertIn("Practise Questions", html_body)
                        self.assertIn("Load PDF", html_body)
                        self.assertIn("Generate Paper", html_body)
                        self.assertNotIn("Generate Model 2027 Paper", html_body)
                        self.assertNotIn("Question Bank", html_body)
                        self.assertIn("login-screen", html_body)
                        self.assertIn("Announcements", html_body)
                        self.assertIn("Admin Settings", html_body)
                    with opener.open(f"{base_url}/static/app.js") as r:
                        js_body = r.read().decode("utf-8")
                        self.assertNotIn("Re-parse PDF", js_body)
                        self.assertIn("/api/biek/${it.id}/delete", js_body)
                        self.assertIn("/api/practice/upload-pdf", js_body)
                        self.assertIn("/api/biek/${it.id}/move-to-students", js_body)
                        self.assertIn("formatRichAnswerHtml", js_body)
                finally:
                    server.shutdown()
                    server.server_close()

                # Direct exporter & Word/PDF output verification
                all_p = db.get_practice_questions()
                pool = [
                    {
                        "question_type": p["question_type"],
                        "question_text": p["question_text"],
                        "options": p.get("options", []),
                        "answer_text": p.get("answer_or_code", ""),
                    }
                    for p in all_p
                ]
                paper = build_test_paper(pool, teacher_name="Sir Muhammad Arham")
                self.assertEqual(paper["sec_a_marks"], 15)
                self.assertEqual(paper["sec_b_marks"], 30)
                self.assertEqual(paper["sec_c_marks"], 30)
                self.assertEqual(paper["total_marks"], 75)
                self.assertEqual(len(paper["short_parts"]), 10)
                self.assertEqual(sum(1 for sp in paper["short_parts"] if sp["or_alt"]), 5)
                self.assertEqual(len(paper["long_items"]), 5)
                self.assertIsNotNone(paper["long_items"][0]["or_alt"])
                self.assertIn("SECTION ‘B’", render_test_preview_html(paper, include_key=False))
                self.assertIn("Answer Key", render_test_preview_html(paper, include_key=True))

                docx_out = export_test_to_docx(paper, tmp_dir / "model_2027.docx")
                pdf_out = export_test_to_pdf(paper, tmp_dir / "model_2027.pdf")
                self.assertTrue(docx_out.is_file() and docx_out.stat().st_size > 1000)
                self.assertTrue(pdf_out.is_file() and pdf_out.stat().st_size > 1000)
            finally:
                db.close()


class TestAuthMFAVisibilityAndAnnouncements(unittest.TestCase):
    def _post_json(self, opener, url: str, payload: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with opener.open(req) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def _get_json(self, opener, url: str) -> tuple[int, dict]:
        try:
            with opener.open(url) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_hashed_passwords_totp_mfa_rbac_move_and_biek_announcements(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = AppPaths(base_dir=Path(tmp))
            db = Database(paths.db_path)
            db.replace_chapters_from_book([
                {"chapter_number": 1, "title": "Computer Systems", "page_range": "01 - 70", "pdf_start_page": 5, "pdf_end_page": 74},
                {"chapter_number": 2, "title": "Computational Thinking & Algorithm", "page_range": "71 - 90", "pdf_start_page": 75, "pdf_end_page": 94},
            ])
            populate_practice_questions_for_chapters(db)

            # Verify passwords are NEVER stored in plaintext in SQLite
            raw_conn = sqlite3.connect(str(paths.db_path))
            users_rows = raw_conn.execute("SELECT username, password_hash FROM users").fetchall()
            raw_conn.close()
            pw_map = dict(users_rows)
            self.assertTrue(pw_map["admin"].startswith("pbkdf2_sha256$"))
            self.assertTrue(pw_map["student"].startswith("pbkdf2_sha256$"))
            self.assertNotIn("admin", pw_map["admin"].split("$")[-1])
            self.assertNotIn("student", pw_map["student"].split("$")[-1])

            # Insert a 2027 BIEK notification to test Move to Students
            biek_id, _ = db.upsert_biek_item({
                "source_id": "biek_official",
                "source_name": "BIEK Karachi",
                "title": "Class XI CS Practical Schedule 2027",
                "url": "https://www.biek.edu.pk/2027/cs_practical.pdf",
                "category": "Date Sheet",
                "detected_year": "2027",
                "auto_label": "NEW BOOK",
                "label_reason": "Year 2027",
            })

            server, port, _ctx = create_server(paths, db, port=0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{port}"

            admin_jar = http.cookiejar.CookieJar()
            admin_op = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPCookieProcessor(admin_jar),
            )
            stu_jar = http.cookiejar.CookieJar()
            stu_op = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                urllib.request.HTTPCookieProcessor(stu_jar),
            )
            try:
                # 1) Admin logs in as admin/admin
                code, res = self._post_json(admin_op, f"{base}/api/auth/login", {"username": "admin", "password": "admin"})
                self.assertEqual(code, 200)
                self.assertTrue(res["ok"])

                # 2) Changing password BEFORE enabling MFA MUST fail cleanly (403 mfa_required)
                code, res = self._post_json(
                    admin_op, f"{base}/api/auth/change-password",
                    {"current_password": "admin", "new_password": "new_admin_pass"},
                )
                self.assertEqual(code, 403)
                self.assertTrue(res.get("mfa_required"))

                # 3) Setup TOTP Authenticator -> receive QR SVG & Base32 secret -> Enable
                code, setup = self._post_json(admin_op, f"{base}/api/auth/mfa/setup", {})
                self.assertEqual(code, 200)
                secret = setup["secret"]
                self.assertIn("otpauth://totp/", setup["otpauth_uri"])
                self.assertIn("<svg", setup["qr_svg"])

                live_mfa = totp_code(secret)
                code, en = self._post_json(admin_op, f"{base}/api/auth/mfa/enable", {"code": live_mfa})
                self.assertEqual(code, 200)
                self.assertTrue(en["mfa_enabled"])

                # 4) Verify MFA first, then change admin password
                code, vf = self._post_json(admin_op, f"{base}/api/auth/verify-mfa", {"mfa_code": totp_code(secret)})
                self.assertEqual(code, 200)
                self.assertTrue(vf["mfa_verified"])

                code, cpw = self._post_json(
                    admin_op, f"{base}/api/auth/change-password",
                    {"current_password": "admin", "new_password": "Admin#2027!"},
                )
                self.assertEqual(code, 200)
                self.assertTrue(cpw["ok"])

                # 5) Re-login as Admin using new password -> asks MFA Step 2 -> verify succeeds
                self._post_json(admin_op, f"{base}/api/auth/logout", {})
                code, step1 = self._post_json(
                    admin_op, f"{base}/api/auth/login",
                    {"username": "admin", "password": "Admin#2027!"},
                )
                self.assertEqual(code, 200)
                self.assertTrue(step1["mfa_required"])
                code, step2 = self._post_json(
                    admin_op, f"{base}/api/auth/login-mfa",
                    {"challenge_token": step1["challenge_token"], "mfa_code": totp_code(secret)},
                )
                self.assertEqual(code, 200)
                self.assertEqual(step2["user"]["role"], "admin")

                # 6) Move BIEK item to Students -> Announcements
                code, mv_biek = self._post_json(admin_op, f"{base}/api/biek/{biek_id}/move-to-students", {})
                self.assertEqual(code, 200)
                self.assertTrue(mv_biek["ok"])

                # 7) Student logs in as student/student -> check defaults (Upload OFF, Move OFF, Solutions OFF, Announcements ON)
                code, s_login = self._post_json(
                    stu_op, f"{base}/api/auth/login",
                    {"username": "student", "password": "student"},
                )
                self.assertEqual(code, 200)
                self.assertEqual(s_login["user"]["role"], "student")
                self.assertFalse(s_login["permissions"]["practice"]["features"]["upload_pdf"])

                # Student sees BIEK Announcement (including pdf_url -> Open PDF when present)
                code, anns = self._get_json(stu_op, f"{base}/api/announcements")
                self.assertEqual(code, 200)
                self.assertEqual(len(anns["announcements"]), 1)
                self.assertIn("Practical Schedule 2027", anns["announcements"][0]["title"])
                self.assertIn("pdf_url", anns["announcements"][0])

                # Student CANNOT upload PDF, CANNOT access /api/biek, CANNOT access Admin permissions
                code, _ = self._get_json(stu_op, f"{base}/api/practice/imports")
                self.assertEqual(code, 403)
                code, _ = self._get_json(stu_op, f"{base}/api/biek")
                self.assertEqual(code, 403)

                # Student solutions are stripped on server by default
                code, pq = self._get_json(stu_op, f"{base}/api/practice/questions?chapter_number=1")
                self.assertEqual(code, 200)
                first_qid = pq["questions"][0]["id"]
                self.assertTrue(all((q.get("answer_or_code") or "") == "" for q in pq["questions"]))

                # Moving a question is blocked for Student by default
                code, _ = self._post_json(
                    stu_op, f"{base}/api/practice/questions/{first_qid}/move",
                    {"chapter_number": 2, "topic_name": "Algorithms, Correctness & Efficiency"},
                )
                self.assertEqual(code, 403)

                # Admin enables view_solutions, move_questions, upload_pdf for Students
                new_perms = dict(s_login["permissions"])
                new_perms["practice"]["features"]["view_solutions"] = True
                new_perms["practice"]["features"]["move_questions"] = True
                new_perms["practice"]["features"]["upload_pdf"] = True
                code, saved_p = self._post_json(admin_op, f"{base}/api/admin/student-permissions", {"permissions": new_perms})
                self.assertEqual(code, 200)
                self.assertTrue(saved_p["ok"])

                # Now Student sees solutions, can access imports, and can Move Question to Ch 2!
                code, pq2 = self._get_json(stu_op, f"{base}/api/practice/questions?chapter_number=1")
                self.assertEqual(code, 200)
                self.assertTrue(any((q.get("answer_or_code") or "").strip() for q in pq2["questions"]))

                code, _ = self._get_json(stu_op, f"{base}/api/practice/imports")
                self.assertEqual(code, 200)

                code, mv_res = self._post_json(
                    stu_op, f"{base}/api/practice/questions/{first_qid}/move",
                    {"chapter_number": 2, "topic_name": "Algorithms, Correctness & Efficiency"},
                )
                self.assertEqual(code, 200)
                self.assertTrue(mv_res["ok"])
            finally:
                server.shutdown()
                server.server_close()
                db.close()

    def test_system_python_imports_pymupdf(self) -> None:
        sys_py = Path("/usr/bin/python3")
        if not sys_py.exists():
            self.skipTest("/usr/bin/python3 not available")
        proc = subprocess.run(
            [str(sys_py), "-c", "import pdf_extractor, exporter; print(bool(pdf_extractor.fitz), bool(exporter.Document))"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(proc.stdout.strip(), "True True")


if __name__ == "__main__":
    unittest.main()
