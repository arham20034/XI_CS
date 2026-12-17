"""
auth_manager.py
Salted PBKDF2-SHA256 password hashing, RFC 6238 TOTP Authenticator MFA + SVG QR codes,
and Student Visibility permission schema & normalization.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse
from typing import Any, Dict, List

import app_config  # noqa: F401  # Ensures .venv site-packages on sys.path before reportlab

try:
    from reportlab.graphics import renderSVG
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing
except ImportError:  # pragma: no cover
    renderSVG = None  # type: ignore
    qr = None  # type: ignore
    Drawing = None  # type: ignore


PBKDF2_ITERATIONS = 200_000

STUDENT_PERMISSION_SCHEMA: List[Dict[str, Any]] = [
    {
        "tab_id": "announcements",
        "label": "Announcements",
        "description": "Notifications pushed from Latest from BIEK by Admin for students.",
        "default_visible": True,
        "features": [
            {
                "key": "view_links",
                "label": "Open official source links in announcements",
                "default": True,
            },
        ],
    },
    {
        "tab_id": "chapters",
        "label": "Chapter Exercises",
        "description": "Chapter-by-chapter textbook exercise questions.",
        "default_visible": True,
        "features": [
            {
                "key": "view_solutions",
                "label": "See exercise solutions & 3D diagrams",
                "default": False,
            },
            {
                "key": "export_pdf",
                "label": "Students can export chapter questions to PDF",
                "default": True,
            },
        ],
    },
    {
        "tab_id": "practice",
        "label": "Practise Questions",
        "description": "Chapter & topic-wise Theory and Coding practice bank.",
        "default_visible": True,
        "features": [
            {
                "key": "view_solutions",
                "label": "See solutions (Show / Hide Solution button)",
                "default": False,
            },
            {
                "key": "move_questions",
                "label": "Move / reassign questions across chapters & topics",
                "default": False,
            },
            {
                "key": "add_questions",
                "label": "Add custom practice questions",
                "default": False,
            },
            {
                "key": "delete_questions",
                "label": "Delete practice questions",
                "default": False,
            },
        ],
    },
    {
        "tab_id": "test",
        "label": "Make a Test",
        "description": "Topic selection and BIEK 2027 format test generation.",
        "default_visible": True,
        "features": [
            {
                "key": "show_answer_key",
                "label": "See Answer Key & Solutions on generated test",
                "default": False,
            },
            {
                "key": "export_files",
                "label": "Download generated test (Word / PDF)",
                "default": True,
            },
        ],
    },
    {
        "tab_id": "model_solutions",
        "label": "Model Paper Solutions",
        "description": "Prepared BIEK model-paper answers with complete solutions.",
        "default_visible": False,
        "features": [
            {
                "key": "download_pdf",
                "label": "Download model-paper solutions as PDF",
                "default": True,
            },
        ],
    },
]


def default_student_permissions() -> Dict[str, Dict[str, Any]]:
    """Build default Student Visibility map (Upload PDF, Move, and Solutions hidden by default)."""
    out: Dict[str, Dict[str, Any]] = {}
    for tab in STUDENT_PERMISSION_SCHEMA:
        out[tab["tab_id"]] = {
            "visible": bool(tab["default_visible"]),
            "features": {f["key"]: bool(f["default"]) for f in tab["features"]},
        }
    return out


def sanitize_student_permissions(raw: Any) -> Dict[str, Dict[str, Any]]:
    """Normalize an incoming or stored permissions dict against STUDENT_PERMISSION_SCHEMA."""
    defaults = default_student_permissions()
    if not isinstance(raw, dict):
        return defaults
    cleaned: Dict[str, Dict[str, Any]] = {}
    for tab in STUDENT_PERMISSION_SCHEMA:
        tid = tab["tab_id"]
        src_tab = raw.get(tid) if isinstance(raw.get(tid), dict) else {}
        vis = bool(src_tab.get("visible", defaults[tid]["visible"]))
        src_feats = src_tab.get("features") if isinstance(src_tab.get("features"), dict) else {}
        feats = {
            f["key"]: bool(src_feats.get(f["key"], defaults[tid]["features"][f["key"]]))
            for f in tab["features"]
        }
        cleaned[tid] = {"visible": vis, "features": feats}
    return cleaned


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, iter_str, salt_hex, digest_hex = (stored_hash or "").split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def hash_session_token(token: str) -> str:
    """Hash an opaque session cookie token with SHA-256 before DB storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_totp_secret() -> str:
    """Return a 160-bit Base32 secret compatible with Google/Microsoft Authenticator."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _decode_base32(secret: str) -> bytes:
    cleaned = "".join(ch for ch in (secret or "").upper() if ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    if not cleaned:
        raise ValueError("Empty TOTP secret.")
    pad = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * pad), casefold=True)


def totp_code(secret: str, for_time: int | None = None, period: int = 30, digits: int = 6) -> str:
    """Compute RFC 6238 HMAC-SHA1 TOTP code for a given UNIX timestamp (default: now)."""
    key = _decode_base32(secret)
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // period
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def verify_totp_code(secret: str, code: str, valid_window: int = 1, period: int = 30) -> bool:
    """Verify a 6-digit TOTP authenticator code allowing +/- valid_window 30-second steps."""
    digits_only = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(digits_only) != 6 or not (secret or "").strip():
        return False
    now_ts = int(time.time())
    for step in range(-valid_window, valid_window + 1):
        expected = totp_code(secret, for_time=now_ts + step * period, period=period)
        if hmac.compare_digest(digits_only, expected):
            return True
    return False


def build_otpauth_uri(username: str, secret: str, issuer: str = "ClassXI-CS-Organiser") -> str:
    """Build standard otpauth:// URI for mobile Authenticator apps."""
    label = urllib.parse.quote(f"{issuer}:{username}")
    params = urllib.parse.urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": "6",
            "period": "30",
        }
    )
    return f"otpauth://totp/{label}?{params}"


def render_qr_svg(data_uri: str, size_px: int = 180) -> str:
    """Render a crisp inline SVG QR code for the Authenticator enrollment page."""
    if qr is None or Drawing is None or renderSVG is None:
        return ""
    widget = qr.QrCodeWidget(data_uri)
    bounds = widget.getBounds()
    w = max(1.0, bounds[2] - bounds[0])
    h = max(1.0, bounds[3] - bounds[1])
    drawing = Drawing(size_px, size_px, transform=[size_px / w, 0, 0, size_px / h, 0, 0])
    drawing.add(widget)
    raw = renderSVG.drawToString(drawing)
    idx = raw.find("<svg")
    return raw[idx:] if idx >= 0 else raw
