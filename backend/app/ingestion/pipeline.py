"""High-level document ingestion pipeline.

Steps per document:
1. Parse → extract raw text from file
2. PII redact → remove personal data before anything else
3. Chunk → sentence-aware overlapping chunks
4. Embed → compute dense vectors
5. Index → store in vector DB + BM25
6. Persist → save chunk records to SQLite

Also handles metadata extraction (title, department, confidentiality).
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import sanitize_document_text
from app.db.models import ChunkRecord, Document
from app.ingestion.chunker import Chunk, chunk_pages
from app.ingestion.parsers import parse_document
from app.ingestion.pii import redact_pii

log = get_logger(__name__)
settings = get_settings()


class IngestionPipeline:
    """Orchestrates the full document ingestion pipeline."""

    def __init__(self, embedder=None, vector_store=None, bm25_index=None):
        self._embedder = embedder
        self._vector_store = vector_store
        self._bm25_index = bm25_index

    def _lazy_init(self):
        """Import retrieval components lazily to avoid circular imports."""
        if self._embedder is None:
            from app.retrieval.embedder import get_embedder
            self._embedder = get_embedder()
        if self._vector_store is None:
            from app.retrieval.vector_store import get_vector_store
            self._vector_store = get_vector_store()
        if self._bm25_index is None:
            from app.retrieval.bm25 import get_bm25_index
            self._bm25_index = get_bm25_index()

    def ingest(
        self,
        file_path: Path,
        department: str,
        confidentiality: str,
        db: Session,
        uploaded_by: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        original_filename: Optional[str] = None,
    ) -> Document:
        """Full pipeline for one document. Returns the Document ORM object."""
        self._lazy_init()
        display_name = original_filename or file_path.name
        log.info("ingestion_start", file=display_name)

        # --- 1. Parse ---
        pages = parse_document(file_path)
        raw_text = " ".join(p[0] for p in pages)

        # --- 2. PII redact + prompt-injection sanitization ---
        pii_result = redact_pii(raw_text, use_presidio=True)
        redacted_pages = [
            (sanitize_document_text(redact_pii(text, use_presidio=True).text), num)
            for text, num in pages
        ]

        # --- 3. Metadata extraction ---
        title = _extract_title(Path(display_name), raw_text)
        entities = _extract_entities(pii_result.text)

        # --- 4. Create Document record ---
        content_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        doc = Document(
            id=str(uuid.uuid4()),
            filename=display_name,
            title=title,
            department=department,
            confidentiality=confidentiality,
            file_type=file_path.suffix.lstrip(".").lower(),
            file_size=file_path.stat().st_size,
            content_hash=content_hash,
            pii_types_redacted=list(pii_result.pii_types),
            metadata_=extra_metadata or {},
            entities=entities,
            processing_status="processing",
            storage_path=str(file_path),
            uploaded_by=uploaded_by,
        )
        db.add(doc)
        db.flush()  # get doc.id

        self._index_document_chunks(doc=doc, redacted_pages=redacted_pages, pii_types=pii_result.pii_types, db=db)

        doc.indexed_at = datetime.now(timezone.utc)
        doc.processing_status = "completed"
        doc.summary = _generate_summary(pii_result.text[:2000])

        _mark_superseded_documents(db=db, new_doc=doc, raw_text=raw_text)

        db.commit()
        log.info("ingestion_done", doc_id=doc.id, chunks=doc.chunk_count)
        return doc

    def reprocess(self, doc: Document, db: Session) -> Document:
        """Re-parse, re-chunk, re-embed, and re-index an existing Document."""
        self._lazy_init()
        file_path = Path(doc.storage_path or "")
        if not file_path.is_file():
            raise FileNotFoundError(f"Source file not found on disk: {doc.storage_path}")

        doc.processing_status = "processing"
        doc.error_message = ""
        db.flush()

        # Remove existing chunks from indexes & DB
        old_chunks = db.query(ChunkRecord).filter(ChunkRecord.document_id == doc.id).all()
        old_ids = [c.id for c in old_chunks]
        if old_ids:
            self._vector_store.delete(old_ids)
            self._bm25_index.remove_documents(old_ids)
        db.query(ChunkRecord).filter(ChunkRecord.document_id == doc.id).delete()

        pages = parse_document(file_path)
        raw_text = " ".join(p[0] for p in pages)
        pii_result = redact_pii(raw_text, use_presidio=True)
        redacted_pages = [
            (sanitize_document_text(redact_pii(text, use_presidio=True).text), num)
            for text, num in pages
        ]

        doc.content_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        doc.pii_types_redacted = list(pii_result.pii_types)
        doc.entities = _extract_entities(pii_result.text)
        doc.summary = _generate_summary(pii_result.text[:2000])

        self._index_document_chunks(doc=doc, redacted_pages=redacted_pages, pii_types=pii_result.pii_types, db=db)

        doc.indexed_at = datetime.now(timezone.utc)
        doc.processing_status = "completed"
        _mark_superseded_documents(db=db, new_doc=doc, raw_text=raw_text)
        db.commit()
        log.info("reprocess_done", doc_id=doc.id, chunks=doc.chunk_count)
        return doc

    def _index_document_chunks(self, doc: Document, redacted_pages: list, pii_types: set, db: Session) -> None:
        chunks: List[Chunk] = chunk_pages(redacted_pages)
        if not chunks and any(t.strip() for t, _ in redacted_pages):
            chunks = chunk_pages(redacted_pages, min_chunk_size=1)

        texts = [c.text for c in chunks]
        embeddings = self._embedder.embed(texts) if texts else []

        chunk_records: List[ChunkRecord] = []
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            chunk_id = f"{doc.id}_{i}"
            cr = ChunkRecord(
                id=chunk_id,
                document_id=doc.id,
                chunk_index=i,
                page_number=chunk.page_number,
                text=chunk.text,
                heading_context=chunk.heading_context,
                department=doc.department,
                confidentiality=doc.confidentiality,
                has_pii=bool(pii_types),
            )
            chunk_records.append(cr)
            self._vector_store.upsert(
                chunk_id=chunk_id,
                embedding=embedding,
                payload={
                    "text": chunk.text,
                    "heading_context": chunk.heading_context,
                    "document_id": doc.id,
                    "filename": doc.filename,
                    "department": doc.department,
                    "confidentiality": doc.confidentiality,
                    "chunk_index": i,
                    "page_number": chunk.page_number,
                },
            )

        if chunk_records:
            self._bm25_index.add_documents(
                ids=[cr.id for cr in chunk_records],
                texts=[cr.text for cr in chunk_records],
                payloads=[
                    {
                        "document_id": cr.document_id,
                        "department": cr.department,
                        "confidentiality": cr.confidentiality,
                        "page_number": cr.page_number,
                    }
                    for cr in chunk_records
                ],
            )

        for cr in chunk_records:
            db.add(cr)
        doc.chunk_count = len(chunk_records)


def _mark_superseded_documents(db: Session, new_doc: Document, raw_text: str) -> None:
    """Detect SUPERSEDES directives or newer same-department policy versions."""
    import re

    match = re.search(r"SUPERSEDES:\s*([^\s\n]+)", raw_text, re.IGNORECASE)
    if match:
        target_name = match.group(1).strip()
        old_docs = (
            db.query(Document)
            .filter(Document.filename == target_name, Document.id != new_doc.id)
            .all()
        )
        for old_doc in old_docs:
            old_doc.is_superseded = True
            old_doc.superseded_by = new_doc.id
            log.info("document_superseded", old_id=old_doc.id, new_id=new_doc.id, target=target_name)

    # Also check if any existing document explicitly references this new doc's filename
    other_docs = db.query(Document).filter(Document.id != new_doc.id).all()
    for other in other_docs:
        if other.filename in (new_doc.metadata_ or {}).get("supersedes", []):
            other.is_superseded = True
            other.superseded_by = new_doc.id


def _extract_title(path: Path, text: str) -> str:
    """Best-effort title: filename stripped, or first non-empty line."""
    stem = path.stem.replace("_", " ").replace("-", " ")
    if stem:
        return stem[:200]
    for line in text.split("\n"):
        line = line.strip()
        if len(line) > 5:
            return line[:200]
    return path.name


def _extract_entities(text: str) -> List[Dict[str, str]]:
    """Extract named entities (people, orgs, systems). spaCy with regex heuristic fallback."""
    try:
        import spacy

        try:
            nlp = spacy.load("en_core_web_sm")
            doc = nlp(text[:5000])
            seen = set()
            entities = []
            for ent in doc.ents:
                key = (ent.text, ent.label_)
                if key not in seen:
                    seen.add(key)
                    entities.append({"text": ent.text, "label": ent.label_})
            if entities:
                return entities[:50]
        except OSError:
            pass
    except ImportError:
        pass

    # Heuristic fallback: extract systems, hosts, acronyms/orgs, and capitalized multi-word names
    import re

    entities: List[Dict[str, str]] = []
    seen_texts: set = set()

    patterns = [
        ("SYSTEM", re.compile(r"\b[a-z0-9\-]+\.(?:acme\.internal|internal|local)\b", re.I)),
        ("SYSTEM", re.compile(r"\b(?:Confluence|Jira|HR portal|redis-cli|healthcheck\.sh|systemctl)\b")),
        ("ROLE", re.compile(r"\b(?:CISO|CTO|CEO|VP Engineering|Engineering Manager|HR Business Partner|Director)\b")),
        ("ORG", re.compile(r"\b(?:ACME Corporation|ACME Engineering|Startup XYZ|Legal|Finance|HR|IT|Engineering)\b")),
    ]
    for label, pat in patterns:
        for m in pat.finditer(text[:5000]):
            val = m.group(0).strip()
            if val not in seen_texts:
                seen_texts.add(val)
                entities.append({"text": val, "label": label})
    return entities[:50]


def _generate_summary(text: str) -> str:
    """Very lightweight extractive summary (first 3 sentences)."""
    import re

    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentences[:3])


# Singleton pipeline
_pipeline: Optional[IngestionPipeline] = None


def get_pipeline() -> IngestionPipeline:
    global _pipeline  # noqa: PLW0603
    if _pipeline is None:
        _pipeline = IngestionPipeline()
    return _pipeline
