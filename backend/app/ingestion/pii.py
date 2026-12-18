"""PII detection and redaction using Microsoft Presidio with spaCy NER fallback.

Detected PII types are stored per document so we can report what was redacted.
No PII should ever appear in chunk text, embeddings, prompts or logs.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Set

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass
class RedactionResult:
    text: str
    pii_types: Set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Regex-based patterns (always available, no ML dependencies)
# ---------------------------------------------------------------------------

_PATTERNS = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("SSN", re.compile(r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b")),
    ("CREDIT_CARD", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("PHONE", re.compile(r"\b(?:\+?\d[\d\s\-().]{7,}\d)\b")),
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("DATE_OF_BIRTH", re.compile(r"\bDOB[:\s]+\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\b", re.I)),
    ("PASSPORT", re.compile(r"\b[A-Z]{1,2}\d{6,9}\b")),
    ("UK_NINO", re.compile(r"\b[A-Z]{2}\d{6}[A-D]\b")),
]


def _regex_redact(text: str) -> RedactionResult:
    pii_types: Set[str] = set()
    for label, pattern in _PATTERNS:
        def _replace(match, lbl=label):
            pii_types.add(lbl)
            return f"[{lbl}]"
        text = pattern.sub(_replace, text)
    return RedactionResult(text=text, pii_types=pii_types)


# ---------------------------------------------------------------------------
# Presidio (optional, best-effort)
# ---------------------------------------------------------------------------

_presidio_analyzer = None
_presidio_anonymizer = None


def _load_presidio():
    global _presidio_analyzer, _presidio_anonymizer  # noqa: PLW0603
    if _presidio_analyzer is not None:
        return True
    try:
        from presidio_analyzer import AnalyzerEngine
        from presidio_anonymizer import AnonymizerEngine

        _presidio_analyzer = AnalyzerEngine()
        _presidio_anonymizer = AnonymizerEngine()
        log.info("presidio_loaded")
        return True
    except Exception as exc:
        log.warning("presidio_unavailable", error=str(exc))
        return False


def _presidio_redact(text: str) -> RedactionResult:
    if not _load_presidio():
        return _regex_redact(text)
    try:
        results = _presidio_analyzer.analyze(text=text, language="en")  # type: ignore[union-attr]
        pii_types = {r.entity_type for r in results}
        anonymized = _presidio_anonymizer.anonymize(text=text, analyzer_results=results)  # type: ignore[union-attr]
        return RedactionResult(text=anonymized.text, pii_types=pii_types)
    except Exception as exc:
        log.warning("presidio_redact_failed", error=str(exc))
        return _regex_redact(text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def redact_pii(text: str, use_presidio: bool = True) -> RedactionResult:
    """Detect and redact PII from text.

    Tries Presidio first (if available), then applies regex patterns as an
    additional pass to catch anything missed.
    """
    if use_presidio:
        result = _presidio_redact(text)
    else:
        result = _regex_redact(text)

    # Always run regex pass on top to catch simple patterns Presidio misses
    extra = _regex_redact(result.text)
    return RedactionResult(
        text=extra.text,
        pii_types=result.pii_types | extra.pii_types,
    )
