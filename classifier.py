"""
classifier.py
1. Classifies scraped BIEK items and PDFs into: NEW BOOK, OLD BOOK, or UNSURE.
2. Dynamically matches questions and SLOs to loaded chapters using chapter titles,
   sub-topics, SLOs, summaries, and book keywords (without hardcoding any chapter list).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

# Common non-discriminative words ignored when matching questions to chapters
STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "can", "could",
    "should", "may", "might", "what", "which", "who", "whom", "whose", "where",
    "when", "why", "how", "define", "explain", "describe", "discuss", "write",
    "short", "note", "notes", "long", "question", "questions", "answer", "any",
    "following", "between", "differentiate", "compare", "contrast", "list",
    "name", "state", "give", "example", "examples", "detail", "briefly", "two",
    "three", "four", "five", "marks", "section", "part", "unit", "chapter",
    "computer", "science", "xi", "class", "student", "students", "using", "used",
    "use", "its", "their", "this", "that", "these", "those", "into", "also",
    "one", "type", "types", "main", "major", "role", "importance",
}

# Patterns indicating NEW BOOK / New Sindh Curriculum 2026
NEW_BOOK_PATTERNS = [
    r"\bnew\s+book\b",
    r"\bnew\s+syllabus\b",
    r"\bnew\s+course\b",
    r"\bnew\s+sindh\s+curriculum\b",
    r"\b2026\s+curriculum\b",
    r"\bcurriculum\s+2026\b",
    r"\brevised\s+curriculum\s+2026\b",
    r"\b2027\s+onwards?\b",
    r"\b2028\s+onwards?\b",
    r"\btest\s+edition\b",
    r"\bbased\s+on\s+new\s+sindh\s+curriculum\b",
]

# Patterns indicating OLD BOOK / pre-2026 syllabus
OLD_BOOK_PATTERNS = [
    r"\bold\s+book\b",
    r"\bold\s+syllabus\b",
    r"\bold\s+course\b",
    r"\bprevious\s+syllabus\b",
    r"\breduced\s+syllabus\b",
    r"\bsince\s+202[0-5]\b",
    r"\bmodel\s+paper\s+202[0-5]\b",
]

# Patterns indicating Class XII / Part II (flag as UNSURE for a Class XI teacher)
PART_II_PATTERNS = [
    r"\bcomputer\s+science\s*[-–]?\s*ii\b",
    r"\bpart\s*[-–]?\s*ii\b",
    r"\bclass\s*[-–]?\s*xii\b",
    r"\bhsc\s*[-–]?\s*ii\b",
    r"\b2nd\s+year\b",
]

PART_I_PATTERNS = [
    r"\bcomputer\s+science\s*[-–]?\s*i\b(?!i)",
    r"\bpart\s*[-–]?\s*i\b(?!i)",
    r"\bclass\s*[-–]?\s*xi\b(?!i)",
    r"\bhsc\s*[-–]?\s*i\b(?!i)",
    r"\b1st\s+year\b",
]


def detect_year(text: str) -> str:
    """Extract the most relevant 4-digit year (preferring 2026/2027+ over older years)."""
    years = re.findall(r"\b(20[1-3]\d)\b", text)
    if not years:
        return ""
    # Prefer the highest year mentioned (e.g. 2027 onward)
    return max(years)


def classify_curriculum_edition(
    title: str,
    url: str = "",
    category: str = "",
    pdf_text: str = "",
) -> Tuple[str, str, str]:
    """
    Classify a scraped item or PDF as ('NEW BOOK' | 'OLD BOOK' | 'UNSURE', reason, detected_year).
    Checks title, URL, category, and optional extracted PDF text.
    """
    combined = f"{title} {url.replace('%20', ' ')} {category} {pdf_text[:6000]}"
    lowered = combined.lower()
    year = detect_year(combined)

    # Check explicit OLD BOOK phrases first
    for pat in OLD_BOOK_PATTERNS:
        if re.search(pat, lowered):
            return "OLD BOOK", "Matches old book / pre-new-curriculum wording", year

    # Check pre-2027 years (2015..2026) — BIEK New Book exam cycle starts 2027 Onwards
    old_years = re.findall(r"\b(201[5-9]|202[0-6])\b", f"{title} {url}")
    has_2027_plus = bool(re.search(r"\b202[7-9]|203\d\b", lowered))
    if old_years and not has_2027_plus:
        return "OLD BOOK", f"Dated {old_years[0]} (before 2027 New Book exam cycle)", year

    # Check Part II (Class XII) warning
    is_part_ii = any(re.search(p, lowered) for p in PART_II_PATTERNS)
    is_part_i = any(re.search(p, lowered) for p in PART_I_PATTERNS)

    # Check explicit NEW BOOK indicators
    for pat in NEW_BOOK_PATTERNS:
        if re.search(pat, lowered):
            if is_part_ii and not is_part_i:
                return (
                    "UNSURE",
                    "New Book curriculum match, but appears to be Class XII / Part-II",
                    year,
                )
            return "NEW BOOK", "Matches New Book / 2027 Onwards", year

    # Year 2027+
    if year and int(year) >= 2027:
        if is_part_ii and not is_part_i:
            return "UNSURE", f"Year {year}, but appears to be Class XII / Part-II", year
        return "NEW BOOK", f"Matches {year} examination cycle (New Book)", year

    if is_part_ii and not is_part_i:
        return "UNSURE", "Appears to be Class XII / Part-II", year

    return "UNSURE", "No explicit 2027 New Book / Old Book marker found", year


# ----------------------------------------------------------------------
# Dynamic Chapter Matching (zero hardcoded chapters)
# ----------------------------------------------------------------------

def tokenize(text: str) -> List[str]:
    """Return meaningful lowercase tokens from text."""
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_+#-]{1,}", text.lower())
    return [w for w in words if w not in STOP_WORDS and len(w) >= 2]


def build_chapter_profiles(chapters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Build weighted phrase & keyword profiles for each chapter from the database.
    Uses chapter title, sub-topics, SLOs, summary, key points, and raw text.
    """
    profiles: List[Dict[str, Any]] = []
    # Compute document frequency across chapters so rare chapter-specific words score higher
    doc_freq: Counter[str] = Counter()
    chapter_raw_tokens: List[Counter[str]] = []

    for ch in chapters:
        raw_blob = " ".join(
            [
                ch.get("title", ""),
                " ".join(ch.get("subtopics", [])),
                " ".join(ch.get("slos", [])),
                ch.get("summary", ""),
                " ".join(ch.get("key_points", [])),
                " ".join(ch.get("keywords", [])),
                ch.get("raw_text", "")[:20000],
            ]
        )
        counts = Counter(tokenize(raw_blob))
        chapter_raw_tokens.append(counts)
        for tok in counts:
            doc_freq[tok] += 1

    num_chapters = max(len(chapters), 1)

    for idx, ch in enumerate(chapters):
        title_tokens = set(tokenize(ch.get("title", "")))
        subtopic_phrases = [
            re.sub(r"^\d+(?:\.\d+)*\s*", "", st).strip().lower()
            for st in ch.get("subtopics", [])
            if len(st.strip()) >= 4
        ]
        subtopic_tokens = set(tokenize(" ".join(subtopic_phrases)))
        slo_tokens = set(tokenize(" ".join(ch.get("slos", []))))
        summary_tokens = set(
            tokenize(ch.get("summary", "") + " " + " ".join(ch.get("key_points", [])))
        )

        # Build weighted token map
        weights: Dict[str, float] = {}
        body_counts = chapter_raw_tokens[idx]
        for tok, cnt in body_counts.items():
            # Inverse chapter frequency boost (unique terms to this chapter score much higher)
            icf = 1.0 + (num_chapters - doc_freq[tok]) / num_chapters
            base = min(cnt, 8) * 0.35 * icf
            weights[tok] = base

        for tok in summary_tokens:
            weights[tok] = weights.get(tok, 0.0) + 2.0
        for tok in slo_tokens:
            weights[tok] = weights.get(tok, 0.0) + 2.5
        for tok in subtopic_tokens:
            weights[tok] = weights.get(tok, 0.0) + 3.5
        for tok in title_tokens:
            weights[tok] = weights.get(tok, 0.0) + 5.0

        profiles.append(
            {
                "id": ch["id"],
                "chapter_number": ch["chapter_number"],
                "title": ch["title"],
                "title_lower": ch["title"].lower(),
                "phrases": [p for p in subtopic_phrases if len(p) >= 5],
                "weights": weights,
            }
        )
    return profiles


def match_text_to_chapter(
    text: str,
    profiles: List[Dict[str, Any]],
    min_score: float = 3.0,
) -> Tuple[Optional[int], float]:
    """
    Match a question or SLO string to the best chapter ID from `profiles`.
    Returns (chapter_id, score) or (None, best_score) if below `min_score` (-> Unsorted).
    """
    if not profiles or not text.strip():
        return None, 0.0

    lowered = text.lower()

    # Direct explicit chapter reference in question text (e.g. "Unit 2" or "Chapter 3")
    explicit = re.search(r"\b(?:chapter|unit)\s*[-:#]?\s*(\d+)\b", lowered)
    if explicit:
        ch_num = int(explicit.group(1))
        for p in profiles:
            if p["chapter_number"] == ch_num:
                return p["id"], 100.0

    q_tokens = tokenize(text)
    if not q_tokens:
        return None, 0.0

    best_id: Optional[int] = None
    best_score = 0.0
    second_score = 0.0

    for prof in profiles:
        score = 0.0
        if prof["title_lower"] and prof["title_lower"] in lowered:
            score += 12.0

        for phrase in prof["phrases"]:
            if phrase in lowered:
                score += 8.0

        weights = prof["weights"]
        matched_tokens = 0
        for tok in set(q_tokens):
            if tok in weights:
                score += weights[tok]
                matched_tokens += 1

        # Slight normalization so very long chapters don't dominate blindly
        if matched_tokens == 0:
            score = 0.0

        if score > best_score:
            second_score = best_score
            best_score = score
            best_id = prof["id"]
        elif score > second_score:
            second_score = score

    if best_id is None or best_score < min_score:
        return None, best_score

    # Require at least a small margin if score is borderline
    if best_score < 5.0 and (best_score - second_score) < 0.8:
        return None, best_score

    return best_id, best_score
