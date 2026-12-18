"""Document parsers for PDF, DOCX, TXT, Markdown and HTML.

Each parser returns a list of (text, page_or_section) tuples so callers can
preserve layout context.  OCR fallback is used when no text layer is detected.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

from app.core.logging import get_logger

log = get_logger(__name__)

PageText = Tuple[str, int]  # (text_block, page_number)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def parse_pdf(path: Path) -> List[PageText]:
    """Extract text with PyMuPDF; fall back to pytesseract OCR."""
    try:
        import fitz  # PyMuPDF

        pages: List[PageText] = []
        doc = fitz.open(str(path))
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text("text")
            if text.strip():
                pages.append((text, page_num))
            else:
                log.info("pdf_ocr_fallback", page=page_num, file=path.name)
                text = _ocr_page(page)
                if text.strip():
                    pages.append((text, page_num))
        return pages
    except ImportError:
        log.warning("pymupdf_missing", advice="pip install pymupdf")
        return _parse_pdf_fallback(path)


def _ocr_page(page) -> str:  # noqa: ANN001
    """Render a fitz page to PIL image and run Tesseract."""
    try:
        import pytesseract
        from PIL import Image

        pix = page.get_pixmap(dpi=200)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        return pytesseract.image_to_string(img)
    except Exception as exc:
        log.warning("ocr_failed", error=str(exc))
        return ""


def _parse_pdf_fallback(path: Path) -> List[PageText]:
    """Last-resort: read raw bytes and hope for embedded text."""
    try:
        import pdfminer.high_level as pdfminer

        text = pdfminer.extract_text(str(path))
        return [(text, 1)]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

def parse_docx(path: Path) -> List[PageText]:
    try:
        from docx import Document

        doc = Document(str(path))
        sections: List[PageText] = []
        buffer: List[str] = []
        section_num = 1
        for para in doc.paragraphs:
            if para.style.name.startswith("Heading") and buffer:
                sections.append(("\n".join(buffer), section_num))
                buffer = []
                section_num += 1
            buffer.append(para.text)
        if buffer:
            sections.append(("\n".join(buffer), section_num))
        return sections
    except ImportError:
        log.warning("python_docx_missing", advice="pip install python-docx")
        return []


# ---------------------------------------------------------------------------
# Plain text / Markdown / HTML
# ---------------------------------------------------------------------------

def parse_txt(path: Path) -> List[PageText]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return [(text, 1)]


def parse_markdown(path: Path) -> List[PageText]:
    """Split on H1-H3 headings to give section context."""
    text = path.read_text(encoding="utf-8", errors="replace")
    return _split_by_headings(text)


def parse_html(path: Path) -> List[PageText]:
    try:
        from bs4 import BeautifulSoup

        html = path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        text = soup.get_text(separator="\n")
        return _split_by_headings(text)
    except ImportError:
        log.warning("bs4_missing", advice="pip install beautifulsoup4")
        text = path.read_text(encoding="utf-8", errors="replace")
        # strip HTML tags crudely
        text = re.sub(r"<[^>]+>", " ", text)
        return [(text, 1)]


def _split_by_headings(text: str) -> List[PageText]:
    """Split markdown/text on lines that look like headings."""
    heading_re = re.compile(r"^(#{1,3}\s.+|={3,}|-{3,})$", re.MULTILINE)
    parts = heading_re.split(text)
    result: List[PageText] = []
    for i, part in enumerate(parts):
        if part.strip():
            result.append((part.strip(), i + 1))
    return result or [(text, 1)]


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

PARSERS = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".txt": parse_txt,
    ".md": parse_markdown,
    ".html": parse_html,
    ".htm": parse_html,
}


def clean_extracted_text(text: str) -> str:
    """Normalize whitespace, fix PDF hyphenated line-wraps, strip control chars."""
    # Remove null bytes and non-printable control chars (except \n, \t)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Rejoin words split across line breaks with a hyphen (common in PDFs)
    text = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1\2", text)
    # Collapse horizontal spaces/tabs
    text = re.sub(r"[ \t]+", " ", text)
    # Collapse 3+ consecutive newlines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_document(path: Path) -> List[PageText]:
    suffix = path.suffix.lower()
    parser = PARSERS.get(suffix)
    if parser is None:
        raise ValueError(f"Unsupported file type: {suffix}")
    raw_pages = parser(path)
    cleaned: List[PageText] = []
    for text, page_num in raw_pages:
        c = clean_extracted_text(text)
        if c:
            cleaned.append((c, page_num))
    return cleaned
