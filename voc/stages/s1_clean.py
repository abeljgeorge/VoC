"""Stage 1 — Cleaning & enrichment.

Reads `items`, writes `clean_items`: deduplicated, language-tagged, and
PII-redacted. `text_redacted` is the ONLY text the LLM is ever shown (I4).

PII redaction uses Microsoft Presidio when available and falls back to regex
for emails/phones if Presidio/spaCy isn't installed yet — so this stage runs on
day one and transparently upgrades once you `pip install` the Tier-1 extras.

Needs no model (NER backend is CPU spaCy, loaded lazily).
"""
from __future__ import annotations

import re
import sqlite3
from typing import Callable

from .. import db

STAGE = "s1_clean"
DEPS = ["s0_ingest"]
NEEDS_MODEL = None

_WS = re.compile(r"\s+")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
# Card numbers: 15 (Amex 4-6-5) or 16 digits, optional space/dash separators.
# Runs before the phone pattern so a card number is never half-redacted.
_CARD = re.compile(r"\b(?:\d[ -]?){14,15}\d\b")
# Phone numbers for the markets in scope (US, UK, India) plus any "+<country>" form:
#   +44 7700 900123 / +1 (212) 555-0123 / any +CC number with separators
#   (212) 555-0123, 212-555-0123, 212.555.0123   (US)
#   07700 900123, 020 7946 0123                    (UK, leading 0)
# Amounts (£10,418.18), dates and reference numbers (DRN-5417793) don't match.
_PHONE = re.compile(
    r"\+\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,3}\b"
    r"|\(\d{3}\)\s?\d{3}[\s.-]\d{4}\b"
    r"|\b\d{3}[.-]\d{3}[.-]\d{4}\b"
    r"|\b0\d{2,4}\s\d{3,4}\s?\d{3,4}\b"
    r"|\b0\d{10}\b"
    r"|\b[6-9]\d{4}[\s-]?\d{5}\b"                    # India mobile: 98765 43210
)
# India national IDs: Aadhaar (12 digits, 4-4-4; never starts 0/1) and PAN.
_AADHAAR = re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_VERSION = "s1-v3"   # bump when the redaction or dedup rules change (part of the cache key)


def input_hash(conn: sqlite3.Connection) -> str:
    rows = conn.execute("SELECT id, text FROM items").fetchall()
    return db.content_hash(db.digest_rows((r["id"], r["text"]) for r in rows), _VERSION)


def run(conn: sqlite3.Connection) -> dict:
    items = conn.execute("SELECT id, text FROM items ORDER BY id").fetchall()
    detect_lang = _build_lang_detector()
    redact = _build_redactor()

    seen: dict[str, str] = {}   # normalized text -> canonical id
    out = []
    n_dupes = 0
    for row in items:
        item_id, text = row["id"], row["text"]
        norm = _WS.sub(" ", text.lower()).strip()

        canonical = seen.get(norm)
        is_dup = canonical is not None
        if is_dup:
            n_dupes += 1
        else:
            seen[norm] = item_id

        out.append(
            (item_id, redact(text), detect_lang(text), int(is_dup), canonical)
        )

    conn.execute("DELETE FROM clean_items")  # rebuild; stage is idempotent
    conn.executemany(
        """INSERT INTO clean_items (id, text_redacted, lang, is_duplicate, dup_of)
           VALUES (?,?,?,?,?)""",
        out,
    )
    conn.commit()
    return {"cleaned": len(out), "duplicates": n_dupes}


# --- Language detection -----------------------------------------------------
def _build_lang_detector() -> Callable[[str], str]:
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0  # deterministic

        def detect_lang(text: str) -> str:
            try:
                return detect(text)
            except Exception:
                return "unknown"

        return detect_lang
    except ImportError:
        return lambda _text: "unknown"


# --- PII redaction ----------------------------------------------------------
def _build_redactor() -> Callable[[str], str]:
    """Prefer Presidio; fall back to regex so the stage never hard-blocks."""
    try:
        from presidio_analyzer import AnalyzerEngine
        from presidio_anonymizer import AnonymizerEngine

        analyzer = AnalyzerEngine()
        anonymizer = AnonymizerEngine()
        entities = ["PERSON", "PHONE_NUMBER", "EMAIL_ADDRESS", "CREDIT_CARD", "LOCATION"]

        def redact(text: str) -> str:
            results = analyzer.analyze(text=text, language="en", entities=entities)
            # Presidio has no Aadhaar/PAN recognizer by default: apply ours after.
            return _regex_redact(anonymizer.anonymize(text=text, analyzer_results=results).text)

        print("    [s1] redactor: Presidio")
        return redact
    except Exception as exc:  # ImportError or model-load failure
        print(f"    [s1] redactor: regex fallback ({type(exc).__name__})")
        return _regex_redact


def _regex_redact(text: str) -> str:
    text = _EMAIL.sub("<EMAIL>", text)
    text = _CARD.sub("<CARD_NUMBER>", text)
    text = _AADHAAR.sub("<ID_NUMBER>", text)     # before phone: 12 digits contain 10
    text = _PAN.sub("<ID_NUMBER>", text)
    text = _PHONE.sub("<PHONE>", text)
    return text
