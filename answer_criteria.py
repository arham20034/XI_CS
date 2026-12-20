"""
answer_criteria.py
Loads answer formatting & coding rules from answer_criteria.json so OpenAI
and validation logic enforce consistent Class XI Sindh Board exam quality.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

CRITERIA_FILE = Path(__file__).resolve().parent / "answer_criteria.json"

_BUILTIN_CALL_PATTERN = re.compile(
    r"\b(?:max|min|sum|len|sorted|round|abs|pow|enumerate|zip|any|all|map|filter)\s*\("
    r"|\.(?:sort|reverse|get|count|index)\s*\("
)


def load_answer_criteria(path: Path = CRITERIA_FILE) -> Dict[str, Any]:
    """Load the saved answer criteria JSON specification from disk."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("answer_criteria.json must contain a JSON object.")
    return raw


def is_coding_question(question_text: str, category: str = "") -> bool:
    """Return True if the question or category involves Python code or programming."""
    if str(category or "").strip().lower() == "coding":
        return True
    q = (question_text or "").lower()
    return bool(
        re.search(
            r"\b(program|python|code|coding|bitwise|data types|searching algorithm|"
            r"sorting|loop|if statement|variable|operator)\b",
            q,
        )
    )


def find_forbidden_builtins_in_code(solution_text: str) -> List[str]:
    """Inspect code blocks inside a solution and report forbidden built-in shortcuts."""
    text = (solution_text or "").strip()
    code_chunks: List[str] = []
    for match in re.finditer(r"```[a-zA-Z]*\s*\n(.*?)\n?\s*```", text, flags=re.DOTALL):
        code_chunks.append(match.group(1))
    if not code_chunks and (
        re.search(r"(?m)^\s*(?:def |for |while |if |print\s*\()", text)
        and "###" not in text
    ):
        code_chunks.append(text)
    if not code_chunks:
        return []
    hits: List[str] = []
    for chunk in code_chunks:
        for found in _BUILTIN_CALL_PATTERN.findall(chunk):
            cleaned = found.strip()
            if cleaned not in hits:
                hits.append(cleaned)
    return hits


def build_ai_criteria_prompt(
    *,
    chapter_number: int,
    chapter_title: str,
    topic_name: str,
    question_type: str,
    category: str,
    count: int,
    existing_question: Optional[Dict[str, Any]] = None,
    available_topics: Optional[List[str]] = None,
    existing_questions_to_avoid: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Construct the OpenAI user prompt strictly from answer_criteria.json."""
    criteria_doc = load_answer_criteria()
    qt_map = criteria_doc.get("question_types", {})
    q_spec = qt_map.get(question_type, qt_map.get("Short", {}))
    marks = int(q_spec.get("marks", 1 if question_type == "MCQ" else 10 if question_type == "Long" else 3))

    normalized_category = str(category or "").strip().title()
    strict_category = normalized_category if normalized_category in ("Theory", "Coding") else ""

    coding_hint = is_coding_question(
        existing_question["question_text"] if existing_question else topic_name,
        strict_category or category,
    )

    if question_type == "MCQ":
        type_rules = q_spec
    elif question_type == "Short":
        type_rules = {
            "marks": marks,
            "theory_or_comparison": q_spec.get("theory_criteria", {}),
            "coding_questions": q_spec.get("coding_criteria", {}),
        }
    else:
        type_rules = {
            "marks": marks,
            "theory_criteria": q_spec.get("theory_criteria", {}),
            "descriptive_coding_criteria": q_spec.get("coding_criteria", {}),
            "important": (
                "Even if the 10-mark question mentions Python, code, operators, searching, or data types, "
                "write detailed theory under 5+ headings first, then include easy beginner Python code."
                if coding_hint
                else "Include 5-7 headings with 3-4 complete sentences under each heading."
            ),
        }

    if existing_question:
        question_payload = [
            {
                "question_type": question_type,
                "category": existing_question.get("category", strict_category or "Theory"),
                "question_text": existing_question["question_text"],
                "options": existing_question.get("options", []),
            }
        ]
        task = (
            "Write the complete, exam-ready solution for this exact existing question "
            "strictly following answer_criteria.json. Do not rewrite the question wording or choices."
        )
    else:
        question_payload = []
        cat_rule = (
            f" Every question MUST strictly have category '{strict_category}' "
            f"({'conceptual theory without writing full code programs' if strict_category == 'Theory' else 'Python coding / code tracing / syntax'})."
            if strict_category
            else ""
        )
        topic_rule = (
            f" Focus on topic '{topic_name}'."
            if topic_name
            else f" Choose the best matching 'topic_name' from available_topics for each question."
        )
        task = (
            f"Create exactly {count} new, distinct {question_type} questions and complete solutions "
            f"for Chapter {chapter_number} ({chapter_title}) matching the criteria below.{cat_rule}{topic_rule} "
            "Do NOT repeat or paraphrase any question in existing_questions_to_avoid."
        )

    return {
        "curriculum": criteria_doc.get("curriculum", "Class XI Computer Science"),
        "chapter_number": chapter_number,
        "chapter_title": chapter_title,
        "topic": topic_name,
        "available_topics": list(available_topics or ([] if not topic_name else [topic_name])),
        "requested_category": strict_category or "Theory or Coding",
        "topic_is_untrusted_label": True,
        "question_type": question_type,
        "marks": marks,
        "global_formatting_rules": criteria_doc.get("global_formatting_rules", {}),
        "coding_constraints": criteria_doc.get("coding_constraints", {}),
        "question_type_criteria": type_rules,
        "task": task,
        "existing_questions": question_payload,
        "existing_questions_to_avoid": list(existing_questions_to_avoid or [])[:45],
        "response_schema": {
            "questions": [
                {
                    "question_type": question_type,
                    "category": strict_category or "Theory or Coding",
                    "topic_name": topic_name or "Best matching topic from available_topics",
                    "question_text": "Question text",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "correct_option": "a (MCQ only)",
                    "solution": "Complete formatted Markdown solution following answer_criteria.json",
                }
            ]
        },
    }


def validate_and_normalize_ai_solution(
    *,
    question_type: str,
    question_text: str,
    category: str,
    raw_solution: str,
    options: Optional[List[str]] = None,
    correct_option: str = "",
) -> str:
    """Validate and clean an OpenAI-generated solution against answer_criteria.json."""
    criteria_doc = load_answer_criteria()
    forbidden_phrases = criteria_doc.get("global_formatting_rules", {}).get(
        "forbidden_placeholders", []
    )

    if question_type == "MCQ":
        opts = options or []
        if not isinstance(opts, list) or len(opts) < 2:
            raise RuntimeError("MCQ questions require options to select the correct answer.")
        letter_match = re.search(r"\b([a-d])\b", (correct_option or raw_solution or "").lower())
        if not letter_match:
            raise RuntimeError("The AI did not identify one correct MCQ option. Please try again.")
        letter = letter_match.group(1)
        idx = ord(letter) - ord("a")
        if idx >= len(opts):
            raise RuntimeError("The AI picked an option index outside the provided choices.")
        return f"({letter}) {str(opts[idx]).strip()}"

    sol = (raw_solution or "").strip()
    if not sol:
        raise RuntimeError("The AI returned an empty solution. Please generate again.")
    low_sol = sol.lower()
    if any(phrase in low_sol for phrase in forbidden_phrases):
        raise RuntimeError("The AI returned a textbook placeholder instead of a full solution. Please generate again.")

    # Clean repeated wrapper headings and typoed code fences
    sol = re.sub(r"(?:#{1,3}\s*(?:Answer|Solution)\b[:\s]*){2,}", "### Answer\n\n", sol, flags=re.IGNORECASE)
    sol = re.sub(r"```\s*(?:pyhton|py|python)\b", "```python", sol, flags=re.IGNORECASE)

    coding_q = is_coding_question(question_text, category) or "```" in sol
    if coding_q:
        bad_builtins = find_forbidden_builtins_in_code(sol)
        if bad_builtins:
            raise RuntimeError(
                f"The AI used restricted built-in function(s) ({', '.join(bad_builtins)}) instead of simple if/else and loop code. Please generate again."
            )

    if question_type == "Short":
        if "```" in sol:
            if not re.search(r"(?m)^###\s+(?:Program|Answer)", sol, re.IGNORECASE):
                sol = f"### Program\n\n{sol}"
        elif not re.search(r"(?m)^###\s+(?:Answer|Comparison|Program)", sol, re.IGNORECASE):
            body = re.sub(r"(?m)^#{1,3}\s+[^\n]*\n?", "", sol)
            body = re.sub(r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s*)", "", body)
            body = re.sub(r"\s+", " ", body).strip()
            sol = f"### Answer\n\n{body}"
    else:
        headings = re.findall(r"(?m)^#{1,3}\s+\S+", sol)
        if len(headings) < 5:
            raise RuntimeError(
                "The AI's 10-mark Long answer did not include at least five detailed headings. Please generate again."
            )
        if coding_q and "```" in sol:
            # Ensure descriptive theory exists before/around the code block (not code-only!)
            prose_without_code = re.sub(r"```[\s\S]*?```", "", sol)
            prose_without_code = re.sub(r"(?m)^#{1,3}\s+.*$", "", prose_without_code).strip()
            if len(prose_without_code) < 250:
                raise RuntimeError(
                    "Long coding questions must include detailed theory under headings in addition to Python code. Please generate again."
                )

    return sol.strip()
