"""Sentence-aware overlapping chunker with heading context preservation.

Strategy:
1. Split text into sentences using simple heuristics (or nltk if available).
2. Build chunks of at most CHUNK_SIZE tokens, with CHUNK_OVERLAP overlap.
3. Each chunk carries the heading it belongs to.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)
settings = get_settings()

_HEADING_RE = re.compile(r"^(#{1,4}\s.+|[A-Z][A-Z ]{5,}:?)$", re.MULTILINE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'])")


@dataclass
class Chunk:
    text: str
    heading_context: str = ""
    chunk_index: int = 0
    page_number: int = 1
    char_start: int = 0
    char_end: int = 0


def _split_sentences(text: str) -> List[str]:
    """Split text into sentences; fall back to punctuation heuristic."""
    try:
        import nltk

        try:
            return nltk.sent_tokenize(text)
        except LookupError:
            nltk.download("punkt_tab", quiet=True)
            return nltk.sent_tokenize(text)
    except ImportError:
        return _SENTENCE_SPLIT.split(text)


def _word_count(text: str) -> int:
    return len(text.split())


def chunk_text(
    text: str,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    min_chunk_size: Optional[int] = None,
) -> List[Chunk]:
    """Split *text* into overlapping, sentence-aligned chunks."""
    chunk_size = chunk_size or settings.CHUNK_SIZE
    chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
    min_chunk_size = min_chunk_size or settings.MIN_CHUNK_SIZE

    sentences = _split_sentences(text)
    chunks: List[Chunk] = []
    current_words: List[str] = []
    current_heading = ""
    char_offset = 0
    chunk_idx = 0

    for sentence in sentences:
        # Detect headings (treat as metadata, not content)
        if _HEADING_RE.match(sentence.strip()):
            current_heading = sentence.strip()[:200]

        words = sentence.split()
        if not words:
            continue

        # If adding this sentence would overflow, flush current buffer
        if current_words and _word_count(" ".join(current_words)) + len(words) > chunk_size:
            chunk_text_str = " ".join(current_words).strip()
            if _word_count(chunk_text_str) >= min_chunk_size:
                chunks.append(
                    Chunk(
                        text=chunk_text_str,
                        heading_context=current_heading,
                        chunk_index=chunk_idx,
                        char_start=char_offset,
                        char_end=char_offset + len(chunk_text_str),
                    )
                )
                chunk_idx += 1
            # Keep overlap portion
            overlap_words = current_words[-chunk_overlap:] if chunk_overlap else []
            current_words = overlap_words + words
        else:
            current_words.extend(words)

    # Flush remainder
    if current_words:
        chunk_text_str = " ".join(current_words).strip()
        if _word_count(chunk_text_str) >= min_chunk_size:
            chunks.append(
                Chunk(
                    text=chunk_text_str,
                    heading_context=current_heading,
                    chunk_index=chunk_idx,
                    char_start=char_offset,
                    char_end=char_offset + len(chunk_text_str),
                )
            )

    return chunks


def chunk_pages(pages: List[tuple], **kwargs) -> List[Chunk]:
    """Chunk a list of (text, page_number) tuples, keeping page metadata."""
    all_chunks: List[Chunk] = []
    global_idx = 0
    for text, page_num in pages:
        page_chunks = chunk_text(text, **kwargs)
        for c in page_chunks:
            c.chunk_index = global_idx
            c.page_number = page_num
            global_idx += 1
            all_chunks.append(c)
    return all_chunks
