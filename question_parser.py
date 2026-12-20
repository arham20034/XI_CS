"""
question_parser.py
Splits extracted PDF or book Exercise text into structured MCQs, Short Questions,
Long Questions, and SLOs, classifies Theory vs Coding, and detects duplicate questions.
"""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any, Dict, FrozenSet, List, Optional, Tuple


def normalize_question_text(text: str) -> str:
    """Normalize a question string for duplicate comparison."""
    cleaned = text.lower().strip()
    cleaned = re.sub(
        r"^(?:q\.?\s*\d+[\).:\s-]*|\(\s*[ivx\da-z]+\s*\)\s*|\d+[\).:\s-]+|[ivx]+[\).:\s-]+)",
        "",
        cleaned,
    )
    cleaned = re.sub(r"[\(\[]\s*\d+\s*(?:marks?|pts?)?\s*[\)\]]\s*$", "", cleaned)
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def compute_question_hash(
    question_type: str, question_text: str, options: Optional[List[str]] = None
) -> str:
    """Compute a deterministic hash so identical questions are never imported twice."""
    norm = f"{question_type.lower()}|{normalize_question_text(question_text)}"
    if options and question_type.upper() == "MCQ":
        norm_opts = "|".join(normalize_question_text(o) for o in options[:4])
        norm = f"{norm}|{norm_opts}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]


def classify_theory_or_coding(text: str) -> str:
    """Tag a question as 'Coding' or 'Theory'."""
    low = text.lower()
    coding_cues = (
        "write a program",
        "python program",
        "in python",
        "python code",
        "python language",
        "write code",
        "output of the following code",
        "find the error in",
        "for loop",
        "while loop",
        "indentation in python",
        "insert comments in python",
        "data types (int",
        "bitwise operators",
        "multiplication table",
        "area of a triangle",
        "greater number in x, y and z",
        "function in python",
        "syntax error",
        "def ",
        "print(",
    )
    if any(cue in low for cue in coding_cues):
        return "Coding"
    return "Theory"


_CONCEPT_STOPWORDS: FrozenSet[str] = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "what", "which", "who", "whom", "whose", "how", "why", "when", "where",
        "you", "your", "we", "our", "they", "their", "its", "it", "us",
        "do", "does", "did", "can", "could", "should", "would", "will", "shall",
        "and", "or", "but", "nor", "so", "in", "on", "at", "by", "with", "from",
        "to", "of", "as", "into", "about", "among", "between", "within", "through",
        "following", "given", "below", "write", "note", "short", "brief", "briefly",
        "detail", "detailed", "explain", "describe", "define", "state", "discuss",
        "illustrate", "list", "name", "mention", "give", "show", "display", "print",
        "prints", "printed", "compute", "calculate", "determine", "find", "check",
        "code", "language", "python", "using", "use", "uses", "that", "this",
        "these", "those", "take", "takes", "entered", "user", "input", "output",
        "result", "value", "values", "example", "examples", "required", "answer",
        "any", "all", "available", "help", "helps", "also", "make", "create",
        "develop", "implement", "question", "concept", "mean", "means",
        "understand", "suitable", "real", "life", "world", "common", "called",
        "correct", "someone", "else", "each", "two", "one", "include", "includes",
        "draw", "complete", "activities", "deliverables", "built", "names", "type",
        "keywords", "descriptions", "form", "table", "solved", "solve",
        "application", "applications", "worked", "expected", "trace", "executes",
        "simple", "problem", "many", "occurred", "programming", "line",
    }
)

_CONCEPT_PHRASE_SYNONYMS: Tuple[Tuple[str, str], ...] = (
    (r"\bcompare\s+(?:any\s+|two\s+)?values?\b", "compare_values"),
    (r"\b(?:differentiate|distinguish|compare|contrast|differences|difference)\b", "diff"),
    (r"`//`|(?:^|\s)//(?:\s|$)", " floor_div_op "),
    (r"`/`|(?:^|\s)/(?:\s|$)", " div_op "),
    (r"\b(?:three\s+)?types?\s+of\s+errors?\b", "python_error_types"),
    (r"\b(?:anf|adn|amd)\b", "and"),
    (r"\bpyhton\b", "python"),
    (r"\b(?:largest|greater|greatest|bigger|maximum)\s+(?:one|number)\b", "largest_number"),
    (r"\bx\s*,\s*y\s*,?\s*and\s+z\b", "three_numbers"),
    (r"\bthree\s+numbers?\b", "three_numbers"),
    (r"\bfor\s+(?:and|vs\.?|versus|or)\s+(?:a\s+)?while(?:\s+loops?)?\b", "for_loop while_loop"),
    (r"\bfor\s+loop\b", "for_loop"),
    (r"\bwhile\s+loop\b", "while_loop"),
    (r"\bnested\s+loop\b", "nested_loop"),
    (r"\bif[\s\-]+elif[\s\-]+else\b", "if_elif_else"),
    (r"\bif[\s\-]+else\b", "if_else"),
    (r"\bnested\s+if(?:\s+statements?)?\b", "nested_if"),
    (r"\band\s+gate\b", "and_gate"),
    (r"\bor\s+gate\b", "or_gate"),
    (r"\bnot\s+gate\b", "not_gate"),
    (r"\bnand\s+gate\b", "nand_gate"),
    (r"\bnor\s+gate\b", "nor_gate"),
    (r"\bxor\s+gate\b", "xor_gate"),
    (r"\bxnor\s+gate\b", "xnor_gate"),
    (r"\b(?:any\s+five|all\s+seven)\s+logic\s+gates?(?:\s*\([^)]+\))?", "logic_gate_group"),
    (r"\blogic\s+gates?\b", "logic_gate"),
    (r"\btruth\s+tables?\b", "truth_table"),
    (r"\blogic\s+circuits?\b", "logic_circuit"),
    (r"\bboolean\s+expressions?\b", "boolean_expression"),
    (r"\bwith\s+(?:er\s+)?diagrams?\b", ""),
    (r"\blogic\s+diagrams?\b", "diagram"),
    (r"\bdata\s+sets?\b", "dataset"),
    (r"\bdatasets?\b", "dataset"),
    (r"\bvariables?\s+and\s+(?:built-in\s+)?data\s+types?(?:\s*\([^)]+\))?", "data_type"),
    (r"\bdata\s+types?(?:\s*\([^)]+\))?", "data_type"),
    (r"\bdatatypes?(?:\s*\([^)]+\))?", "data_type"),
    (r"\bbinary\s+search(?:ing)?\b", "binary_search"),
    (r"\blinear\s+search(?:ing)?\b", "linear_search"),
    (r"\bselection\s+sort(?:ing)?\b", "selection_sort"),
    (r"\bbubble\s+sort(?:ing)?\b", "bubble_sort"),
    (r"\bsearching\s+algorithms?\b", "search_algorithm"),
    (r"\bsorting\s+algorithms?\b", "sort_algorithm"),
    (r"\bbitwise\s+operators?\b", "bitwise_operator"),
    (r"\bcontrol\s+structures?\b", "control_structure"),
    (r"\bexception\s+handling\b", "exception_handling"),
    (r"\barea\s+of\s+(?:a\s+)?triangle\b", "area_triangle"),
    (r"\bmultiplication\s+table\b", "multiplication_table"),
    (r"\bprime\s+numbers?\b", "prime_number"),
    (r"\beven\s+or\s+odd\b", "even_odd"),
    (r"\bsoftware\s+development\s+life\s+cycle\b", "sdlc"),
    (r"\b(?:phases?|stages?)\s+of\s+sdlc\b", "sdlc"),
    (r"\bartificial\s+intelligence\b", "ai"),
    (r"\bdatabase\s+management\s+systems?\b", "dbms"),
    (r"\bentity[\s\-]+relationship\b", "er_model"),
    (r"\bdatabase\s+relationships?\b", "database_relationship"),
    (r"\b(?:all\s+three\s+)?(?:types?\s+of\s+)?database_relationship(?:\s*\([^)]+\))?", "database_relationship"),
    (r"\bone[\s\-]+to[\s\-]+one\b", "one_to_one"),
    (r"\bone[\s\-]+to[\s\-]+many\b", "one_to_many"),
    (r"\bmany[\s\-]+to[\s\-]+many\b", "many_to_many"),
    (r"\bqualitative\s+and\s+quantitative\b", "qualitative_quantitative"),
    (r"\bpattern\s+recognition\b", "pattern_recognition"),
    (r"\bkarnaugh\s+map|\bk[\s\-]?map\b", "kmap"),
    (r"\b3[\s\-]*(?:variable|var)\b", "3var"),
    (r"\bprimary\s+(?:source\s+of\s+(?:data|information)|data)\b", "primary_data"),
    (r"\bsecondary\s+(?:source\s+of\s+(?:data|information)|data)\b", "secondary_data"),
    (r"\bselection\s+statements?(?:\s*\([^)]+\))?", "selection_statement"),
)

_CONCEPT_PLURAL_MAP: Dict[str, str] = {
    "algorithms": "algorithm", "loops": "loop", "operators": "operator",
    "numbers": "number", "marks": "mark", "tables": "table", "variables": "variable",
    "statements": "statement", "conditions": "condition", "functions": "function",
    "records": "record", "keys": "key", "octets": "octet", "responses": "response",
    "ages": "age", "entries": "entry", "systems": "system", "theorems": "theorem",
    "laws": "law", "pillars": "pillar", "properties": "property",
    "relationships": "relationship", "sensors": "sensor", "actuators": "actuator",
    "models": "model", "comments": "comment", "layers": "layer", "phases": "phase",
    "points": "point", "sources": "source", "datasets": "dataset", "datatypes": "data_type",
    "errors": "error", "symbols": "diagram", "diagrams": "diagram", "syntax": "diagram",
}


def _extract_question_expressions(raw: str) -> FrozenSet[str]:
    """Capture explicit algebraic/Boolean formulas so different truth-table problems stay distinct."""
    exprs = set()
    for match in re.finditer(r"(?:\b[FY]\s*(?:\([^)]+\))?\s*=\s*[^\n.;]+)", raw, re.IGNORECASE):
        expr = match.group(0).lower().replace("½", "1/2").replace("·", "*").replace("•", "*")
        expr = re.sub(r"\s+", "", expr).rstrip(".")
        exprs.add(expr)
    return frozenset(exprs)


def _clean_question_for_concept(text: str) -> str:
    cleaned = (text or "").lower().strip()
    cleaned = cleaned.replace("½", "1/2").replace("–", "-").replace("—", "-").replace("’", "'")
    cleaned = re.sub(
        r"^(?:q\.?\s*\d+[\).:\s-]*|\(\s*[ivx\da-z]+\s*\)\s*|\d+[\).:\s-]+|[ivx]+[\).:\s-]+)",
        "",
        cleaned,
    )
    cleaned = re.sub(r"[\(\[]\s*(?:give\s+)?\d+\s*(?:marks?|pts?|points?)?\s*[\)\]]", "", cleaned)
    cleaned = re.sub(r"\s+(?:example|e\.g\.|for\s+example)\s*[:\-].*$", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"\s+hint\s*[:\-].*$", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"\s+part\s+\d+\s*[:\-].*$", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"\[area\s*=.*?\]", "", cleaned)
    cleaned = re.sub(r"\(\s*(?:ai|1:1|m:n|1:m)\s*\)", "", cleaned)
    cleaned = re.sub(r"\(\s*[&,|\^~<>+\-*/\s]+\s*\)", "", cleaned)
    for pattern, replacement in _CONCEPT_PHRASE_SYNONYMS:
        cleaned = re.sub(pattern, replacement, cleaned)
    cleaned = re.sub(r"[^a-z0-9_\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


@lru_cache(maxsize=4096)
def question_concept_profile(
    text: str,
) -> Tuple[FrozenSet[str], str, FrozenSet[str], FrozenSet[str]]:
    """Build a cached normalized concept profile for same-concept comparison."""
    expressions = _extract_question_expressions(text or "")
    cleaned = _clean_question_for_concept(text or "")
    tokens = set()
    for word in cleaned.split():
        word = _CONCEPT_PLURAL_MAP.get(word, word)
        if word in _CONCEPT_STOPWORDS or re.fullmatch(r"_+", word):
            continue
        if len(word) == 1 and not word.isdigit():
            continue
        tokens.add(word)
    numbers = frozenset(word for word in tokens if word.isdigit())
    return frozenset(tokens), cleaned, expressions, numbers


def are_same_concept_questions(text_a: str, text_b: str) -> bool:
    """
    Return True when two question prompts ask about the same core concept or task
    with only minor wording, punctuation, stopword, or typo differences.
    """
    tokens_a, clean_a, exprs_a, nums_a = question_concept_profile(text_a or "")
    tokens_b, clean_b, exprs_b, nums_b = question_concept_profile(text_b or "")
    if not clean_a or not clean_b:
        return False
    # Distinct Boolean/algebraic expressions or numeric thresholds must remain separate questions.
    if exprs_a and exprs_b and exprs_a != exprs_b:
        return False
    if nums_a and nums_b and nums_a != nums_b:
        return False
    if clean_a == clean_b:
        return True
    if tokens_a and tokens_b:
        if tokens_a == tokens_b:
            return True
        # Match tokens 1-to-1 so compound slugs (linear_search vs binary_search) never double-count.
        remaining_b = list(tokens_b)
        matched = 0
        for tok_a in tokens_a:
            if tok_a in remaining_b:
                remaining_b.remove(tok_a)
                matched += 1
            elif "_" not in tok_a and len(tok_a) >= 5:
                for tok_b in list(remaining_b):
                    if (
                        "_" not in tok_b
                        and len(tok_b) >= 5
                        and SequenceMatcher(None, tok_a, tok_b).ratio() >= 0.82
                    ):
                        remaining_b.remove(tok_b)
                        matched += 1
                        break
        union = len(tokens_a | tokens_b)
        min_len = min(len(tokens_a), len(tokens_b))
        jaccard = matched / max(1, union)
        containment = matched / max(1, min_len)
        if min_len >= 2 and containment >= 0.85 and jaccard >= 0.62:
            return True
        if min_len >= 2 and containment >= 0.99 and len(tokens_a ^ tokens_b) <= 2:
            return True
    return SequenceMatcher(None, clean_a, clean_b).ratio() >= 0.82


def question_matches_search(question_text: str, query: str) -> bool:
    """
    Match `query` against `question_text` case-insensitively at whole-word / consecutive-phrase level:
      - "for" matches questions containing the standalone word "for" (not "information").
      - "for and" matches questions where "for" and "and" appear side-by-side in order.
    """
    raw_query = re.sub(r"\s+", " ", (query or "").strip())
    if not raw_query:
        return True
    normalized_text = re.sub(r"\s+", " ", (question_text or "").strip())
    if not normalized_text:
        return False
    tokens = raw_query.split(" ")
    phrase_pattern = r"\s+".join(re.escape(tok) for tok in tokens)
    if raw_query[0].isalnum():
        phrase_pattern = r"(?<![a-z0-9])" + phrase_pattern
    if raw_query[-1].isalnum():
        phrase_pattern = phrase_pattern + r"(?![a-z0-9])"
    return re.search(phrase_pattern, normalized_text, re.IGNORECASE) is not None


def find_duplicate_groups(
    questions: List[Dict[str, Any]],
    similarity_threshold: float = 0.88,
) -> List[List[Dict[str, Any]]]:
    """
    Group questions that are exact or near-duplicates (within the same question_type).
    Returns a list of groups, where each group has >= 2 questions (keep index 0, remove rest).
    """
    by_type: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    for q in questions:
        qtype = q.get("question_type", "Short")
        norm = normalize_question_text(q.get("question_text", ""))
        if not norm:
            continue
        by_type.setdefault(qtype, []).append((norm, q))

    groups: List[List[Dict[str, Any]]] = []
    for _qtype, items in by_type.items():
        used = [False] * len(items)
        for i in range(len(items)):
            if used[i]:
                continue
            norm_i, q_i = items[i]
            group = [q_i]
            used[i] = True
            for j in range(i + 1, len(items)):
                if used[j]:
                    continue
                norm_j, q_j = items[j]
                if norm_i == norm_j:
                    is_dup = True
                elif abs(len(norm_i) - len(norm_j)) > max(len(norm_i), len(norm_j)) * 0.35:
                    is_dup = False
                else:
                    ratio = SequenceMatcher(None, norm_i, norm_j).ratio()
                    is_dup = ratio >= similarity_threshold
                if is_dup:
                    group.append(q_j)
                    used[j] = True
            if len(group) > 1:
                groups.append(group)
    return groups


def _extract_answer_key_map(text: str) -> Dict[str, str]:
    """Look for an Answer Key section at the bottom of a paper/exercise and map q_num -> answer."""
    key_map: Dict[str, str] = {}
    m = re.search(
        r"(?:answer\s+key|answers?|key)\s*[:\n](.+)$", text, re.IGNORECASE | re.DOTALL
    )
    if not m:
        return key_map
    tail = m.group(1)[:3000]
    for match in re.finditer(
        r"(?:\b(\d{1,2})|\(([ivx]+)\))\s*[\).:\-\s]+\(?([a-dA-D])\)?\b", tail
    ):
        qnum = match.group(1) or match.group(2)
        ans = match.group(3).upper()
        if qnum:
            key_map[qnum.lower()] = ans
    return key_map


def _split_inline_options(block: str) -> Tuple[str, List[str]]:
    """
    Given a text block for a single MCQ, split out the question stem and options:
    supports (a)/(b)/(c)/(d), a)/b)/c)/d), A)/B)/C)/D), A./B./C./D.
    """
    opt_pattern = re.compile(
        r"(?:^|\s)(?:\(([a-dA-D])\)|([a-dA-D])[\).])\s+"
    )
    matches = list(opt_pattern.finditer(block))
    if len(matches) >= 2:
        stem = block[: matches[0].start()].strip()
        options: List[str] = []
        for idx, m in enumerate(matches):
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(block)
            opt_text = block[m.end() : end].strip()
            opt_text = re.sub(r"\s+", " ", opt_text)
            if opt_text:
                options.append(opt_text)
        return re.sub(r"\s+", " ", stem), options[:5]
    return re.sub(r"\s+", " ", block).strip(), []


def _clean_extracted_question_text(text: str) -> str:
    """Remove PDF/OCR debris and marks annotations without changing question meaning."""
    cleaned = re.sub(r"\[\s*\d{1,2}\s*(?:marks?|m)?\s*\]", " ", text, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\s*[\[(]\s*(?:(?:marks?)\s*[:=]?\s*)?\d{1,2}\s*(?:marks?)?\s*[\])]\s*[.!]?\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+\d{1,2}\s+marks?\s*[.!]?\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+([,.;:?!])", r"\1", cleaned)
    cleaned = re.sub(r"([!?.,])\1{1,}", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" \t\r\n-–—")
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _guess_question_type(text: str, active_section: str) -> str:
    """Decide 'MCQ', 'Short', or 'Long' using section context and question cues."""
    if active_section in ("MCQ", "Short", "Long"):
        return active_section

    lowered = text.lower()
    if re.search(r"\([a-d]\).*\([b-d]\)", lowered) or re.search(
        r"\ba[\).]\s+.+\bb[\).]\s+", lowered
    ):
        return "MCQ"

    marks_m = re.search(r"[\(\[]\s*(\d{1,2})\s*(?:marks?)?\s*[\)\]]", lowered)
    if marks_m:
        marks = int(marks_m.group(1))
        if marks >= 6:
            return "Long"
        if 2 <= marks <= 5:
            return "Short"

    long_cues = (
        "explain in detail",
        "describe in detail",
        "detailed note",
        "draw and explain",
        "explain any five",
        "explain software development life cycle",
        "explain python data types",
        "explain database relationship",
        "write a note on different bitwise",
        "which is the best for large data sets",
    )
    if any(c in lowered for c in long_cues) or len(text) > 220:
        return "Long"

    return "Short"


def _split_or_alternatives(block: str) -> List[str]:
    """Split BIEK 'OR' alternative questions into individual clean questions."""
    parts = re.split(r"\s+\bOR\b\s+", block)
    return [p.strip() for p in parts if len(p.strip()) >= 12]


def parse_questions_from_text(
    text: str,
    paper_name: str = "",
    year: str = "",
    source_type: str = "biek_paper",
    source_url: str = "",
) -> List[Dict[str, Any]]:
    """
    Parse raw extracted text from BIEK model papers (including smart quotes and
    '2. i) ... OR ...' / '1) ... A) ...' format) or book exercises into questions.
    """
    if not text or not text.strip():
        return []

    answer_key = _extract_answer_key_map(text)
    # Normalize smart quotes and Word Symbol PUA math glyphs so equations read cleanly
    norm_text = text
    for bad, good in (
        ("\u2018", "'"),
        ("\u2019", "'"),
        ("\u201c", '"'),
        ("\u201d", '"'),
        ("\uf03d", "="),
        ("\uf0d7", "·"),
        ("\uf02b", "+"),
        ("\uf02d", "-"),
        ("\uf0ad", "-"),
        ("\uf053", "Σ"),
        ("\uf0e5", "Σ"),
        ("\uf028", "("),
        ("\uf029", ")"),
        ("\uf0b4", "×"),
    ):
        norm_text = norm_text.replace(bad, good)
    lines = [ln.strip() for ln in norm_text.splitlines()]

    active_section = ""
    in_mcq_note_block = False
    raw_items: List[Tuple[str, str, str]] = []  # (section_hint, q_num, block_text)

    current_num = ""
    current_lines: List[str] = []

    def flush_current() -> None:
        nonlocal current_num, current_lines
        joined = "\n".join(current_lines).strip()
        if len(joined) >= 12:
            raw_items.append((active_section, current_num, joined))
        current_num = ""
        current_lines = []

    section_mcq_re = re.compile(
        r"section\s*[-–:]?\s*'?a'?|multiple\s+choice\s+questions|\bm\.?c\.?q\.?s?\b|objective\s+part",
        re.IGNORECASE,
    )
    section_short_re = re.compile(
        r"section\s*[-–:]?\s*'?b'?|short[\s\-]+answer\s+questions|short\s+questions",
        re.IGNORECASE,
    )
    section_long_re = re.compile(
        r"section\s*[-–:]?\s*'?c'?|detailed[\s\-]+answer|descriptive[\s\-]+answer|long\s+questions",
        re.IGNORECASE,
    )

    # Question starters:
    # "2. i) What is...", "1) A digital signal...", "i) Write a program...", "3. Explain...", "Q1. ..."
    q_start_re = re.compile(
        r"^(?:"
        r"(?:\d{1,2}\s*\.\s*)?(?:\(([ivx]{1,5})\)|([ivx]{1,5})[\).:])"  # 2. i) ... or i) ... or (iv)
        r"|Q\.?\s*(\d{1,2})\s*[\).:\-]?"                               # Q1. or Q.2:
        r"|(\d{1,2})[\).:]"                                            # 1) or 3.
        r")\s+(.+)$",
        re.IGNORECASE,
    )

    skip_header_re = re.compile(
        r"^(?:board\s+of\s+intermediate|sir\s+wajid\s+group\s+coaching|teacher\s*:|"
        r"intermediate\s+examination|according\s+to\s+new\s+book|"
        r"model\s+question\s+paper|computer\s+science\s+paper|science\s+general\s+group|"
        r"max\.?\s*marks|time\s*:|marks\s*:|page\s+\d+|-{4,}|"
        r"(?:[ivx]+\)\s*)?(?:avoid\s+pencil|use\s+only\s+blue|this\s+section\s+consists|the\s+correct\s+answer\s+bubble))",
        re.IGNORECASE,
    )

    for line in lines:
        if not line:
            continue
        if skip_header_re.match(line):
            continue
        if re.match(r"^(?:answer\s+key|correct\s+answers?)\b", line, re.IGNORECASE):
            flush_current()
            break

        if section_mcq_re.search(line) and len(line) < 95:
            flush_current()
            active_section = "MCQ"
            in_mcq_note_block = False
            continue
        if section_short_re.search(line) and len(line) < 95:
            flush_current()
            active_section = "Short"
            in_mcq_note_block = False
            continue
        if section_long_re.search(line) and len(line) < 95:
            flush_current()
            active_section = "Long"
            in_mcq_note_block = False
            continue

        # Skip Section A 'NOTE: i) ... v)' instructions until 'Choose the correct answer'
        if active_section == "MCQ" and re.match(r"^note\s*:", line, re.IGNORECASE):
            flush_current()
            in_mcq_note_block = True
            continue
        if re.search(r"choose\s+the\s+correct\s+answer", line, re.IGNORECASE):
            flush_current()
            in_mcq_note_block = False
            continue
        if re.match(r"^note\s*:\s*answer\s+(?:all|any)", line, re.IGNORECASE):
            continue
        if in_mcq_note_block:
            continue

        # Handle "OR" on its own line in Section B / C by keeping it inside block for splitting
        if line == "OR" and current_lines:
            current_lines.append("OR")
            continue

        # Skip standalone empty sub-question markers like "xi)"
        if re.fullmatch(r"\(?[ivx]{1,5}\)?[\).:]?", line, re.IGNORECASE):
            continue

        # Guard against MCQ option lines like "A) Infinite values  B) Only two values"
        if active_section == "MCQ" and re.match(r"^(?:\([a-dA-D]\)|[a-dA-D][\).])\s+", line):
            if current_lines:
                current_lines.append(line)
            continue

        m = q_start_re.match(line)
        if m:
            qnum = m.group(1) or m.group(2) or m.group(3) or m.group(4) or ""
            rest = m.group(5).strip()
            # Skip Section A instruction wrapper "1. Choose the correct answer..."
            if "choose the correct answer" in rest.lower():
                continue
            flush_current()
            current_num = qnum.lower()
            current_lines = [rest]
        else:
            if current_lines:
                current_lines.append(line)

    flush_current()

    parsed: List[Dict[str, Any]] = []
    seen_hashes = set()

    for sec_hint, qnum, block in raw_items:
        # Split inline "OR" alternatives in Short/Long questions
        sub_blocks = _split_or_alternatives(block) if sec_hint != "MCQ" else [block]

        for sub in sub_blocks:
            qtype = _guess_question_type(sub, sec_hint)
            options: List[str] = []
            qtext = sub

            if qtype == "MCQ":
                stem, opts = _split_inline_options(sub)
                if len(opts) >= 2:
                    qtext = stem
                    options = opts
                else:
                    qtext = re.sub(r"\s+", " ", sub).strip()
                    if len(qtext) < 18:
                        continue
                    qtype = _guess_question_type(qtext, "")
            else:
                qtext = re.sub(r"\s+", " ", sub).strip()

            qtext = _clean_extracted_question_text(qtext)

            if len(qtext) < 15 or qtext.lower().startswith(
                ("instructions", "note:", "attempt all", "answer all", "answer any")
            ):
                continue

            ans = ""
            if qtype == "MCQ" and qnum and qnum in answer_key:
                letter = answer_key[qnum]
                idx = ord(letter) - ord("A")
                if 0 <= idx < len(options):
                    ans = f"({letter}) {options[idx]}"
                else:
                    ans = letter

            qhash = compute_question_hash(qtype, qtext, options)
            if qhash in seen_hashes:
                continue
            seen_hashes.add(qhash)

            parsed.append(
                {
                    "question_type": qtype,
                    "question_text": qtext,
                    "options": options,
                    "answer_text": ans,
                    "category": classify_theory_or_coding(qtext),
                    "source_type": source_type,
                    "paper_name": paper_name,
                    "year": year,
                    "source_url": source_url,
                    "normalized_hash": qhash,
                }
            )

    return parsed


def extract_slos_from_text(text: str) -> List[str]:
    """
    Extract Student Learning Outcomes (SLOs) from a chapter's opening page or a syllabus PDF.
    """
    if not text:
        return []
    slos: List[str] = []
    seen = set()

    patterns = [
        r"(?:student\s+learning\s+outcomes|learning\s+outcomes|slos?)\s*:?(.*?)(?:\n\s*\d+\.\d+\s+[A-Z]|\n\s*introduction\b|\n\s*unit\s+\d+|\Z)",
    ]
    blocks: List[str] = []
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE | re.DOTALL):
            blocks.append(m.group(1)[:4000])

    if not blocks:
        blocks = [text]

    bloom_re = re.compile(
        r"^(?:[•\-\*]|\d+[\).]|[a-z][\).])?\s*"
        r"((?:define|explain|describe|identify|differentiate|compare|apply|demonstrate|"
        r"understand|analyze|analyse|design|write|develop|construct|evaluate|classify|"
        r"state|list|illustrate|convert|solve|use|discuss|create)\b.+)$",
        re.IGNORECASE,
    )

    for blk in blocks:
        for raw_ln in blk.splitlines():
            ln = raw_ln.strip()
            if len(ln) < 18 or len(ln) > 260:
                continue
            if "after the completion of this unit" in ln.lower():
                continue
            m = bloom_re.match(ln)
            if m:
                cleaned = re.sub(r"\s+", " ", m.group(1)).strip()
                key = cleaned.lower()
                if key not in seen:
                    seen.add(key)
                    slos.append(cleaned)

    return slos[:25]
