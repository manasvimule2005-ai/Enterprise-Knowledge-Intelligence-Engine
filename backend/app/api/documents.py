"""Documents router: upload, list, delete."""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import ChunkRecord, Document, User
from app.db.session import get_db
from app.ingestion.pipeline import get_pipeline

log = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_EXT = set(settings.ALLOWED_EXTENSIONS)
MAX_SIZE = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    title: str
    department: str
    confidentiality: str
    file_type: str
    file_size: int
    chunk_count: int
    pii_types_redacted: list
    entities: list = []
    summary: str
    is_superseded: bool
    superseded_by: Optional[str] = None
    processing_status: str = "completed"
    created_at: str


class DocumentChunkOut(BaseModel):
    id: str
    chunk_index: int
    page_number: int = 1
    heading_context: str
    text: str


class DocumentDetailOut(DocumentOut):
    content: str
    chunks: List[DocumentChunkOut] = []


VALID_CONFIDENTIALITIES = {"public", "internal", "confidential", "restricted"}


@router.post("", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    department: str = Form("general"),
    confidentiality: str = Form("internal"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("manager")),
):
    clean_name = Path(file.filename or "").name
    # Validate extension
    suffix = Path(clean_name).suffix.lstrip(".").lower()
    if suffix not in ALLOWED_EXT:
        raise HTTPException(400, detail=f"File type '{suffix}' not allowed. Supported: {', '.join(sorted(ALLOWED_EXT))}")

    if confidentiality.lower() not in VALID_CONFIDENTIALITIES:
        raise HTTPException(400, detail=f"Invalid confidentiality level '{confidentiality}'")

    from app.retrieval.acl import can_upload_document

    clean_dept = department.strip().lower()
    clean_conf = confidentiality.strip().lower()
    if not can_upload_document(current_user.role, current_user.department, clean_dept, clean_conf):
        raise HTTPException(
            403,
            detail=f"Role '{current_user.role}' in '{current_user.department}' cannot upload '{clean_conf}' documents to '{clean_dept}'.",
        )

    # Validate size
    contents = await file.read()
    if len(contents) == 0:
        raise HTTPException(400, detail="Uploaded file is empty")
    if len(contents) > MAX_SIZE:
        raise HTTPException(413, detail=f"File too large (max {settings.MAX_UPLOAD_SIZE_MB}MB)")

    # Duplicate check
    content_hash = hashlib.sha256(contents).hexdigest()
    existing = (
        db.query(Document)
        .filter(
            Document.content_hash == content_hash,
            Document.department == department.strip().lower(),
            Document.confidentiality == confidentiality.strip().lower(),
        )
        .first()
    )
    if existing:
        raise HTTPException(
            409,
            detail=f"Duplicate document already indexed: '{existing.filename}' (id: {existing.id}).",
        )

    # Save to uploads dir
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}_{clean_name}"
    file_path = upload_dir / unique_name
    file_path.write_bytes(contents)

    # Ingest
    try:
        pipeline = get_pipeline()
        doc = pipeline.ingest(
            file_path=file_path,
            department=department.strip().lower(),
            confidentiality=confidentiality.strip().lower(),
            db=db,
            uploaded_by=current_user.id,
            original_filename=clean_name,
        )
        return {
            "id": doc.id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "chunks": doc.chunk_count,
            "processing_status": doc.processing_status,
        }
    except Exception as exc:
        log.error("upload_failed", error=str(exc))
        file_path.unlink(missing_ok=True)
        raise HTTPException(500, detail=str(exc))


@router.get("", response_model=List[DocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.retrieval.acl import can_access_document

    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    authorized_docs = [
        d
        for d in docs
        if can_access_document(current_user.role, current_user.department, d.department, d.confidentiality)
    ]
    return [
        DocumentOut(
            id=d.id,
            filename=d.filename,
            title=d.title,
            department=d.department,
            confidentiality=d.confidentiality,
            file_type=d.file_type,
            file_size=d.file_size,
            chunk_count=d.chunk_count,
            pii_types_redacted=d.pii_types_redacted or [],
            entities=d.entities or [],
            summary=d.summary,
            is_superseded=d.is_superseded,
            superseded_by=d.superseded_by,
            processing_status=d.processing_status or "completed",
            created_at=str(d.created_at),
        )
        for d in authorized_docs
    ]


@router.get("/graph")
def get_knowledge_graph(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return ACL-filtered document-entity knowledge graph."""
    from app.retrieval.acl import can_access_document

    docs = [
        d
        for d in db.query(Document).all()
        if can_access_document(current_user.role, current_user.department, d.department, d.confidentiality)
    ]

    nodes = []
    edges = []
    entity_ids = set()

    for d in docs:
        nodes.append({
            "id": d.id,
            "label": d.filename,
            "type": "document",
            "department": d.department,
            "confidentiality": d.confidentiality,
            "is_superseded": d.is_superseded,
        })
        if d.superseded_by:
            edges.append({
                "source": d.superseded_by,
                "target": d.id,
                "relation": "SUPERSEDES",
            })
        for ent in (d.entities or []):
            ent_name = ent.get("text", "")
            ent_label = ent.get("label", "ENTITY")
            if not ent_name:
                continue
            eid = f"ent:{ent_label}:{ent_name}"
            if eid not in entity_ids:
                entity_ids.add(eid)
                nodes.append({
                    "id": eid,
                    "label": ent_name,
                    "type": "entity",
                    "entity_label": ent_label,
                })
            edges.append({
                "source": d.id,
                "target": eid,
                "relation": "MENTIONS",
            })

    return {"nodes": nodes, "edges": edges}


@router.get("/{doc_id}", response_model=DocumentDetailOut)
def get_document_detail(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """View a document's metadata and extracted/redacted text content (ACL-checked)."""
    from app.retrieval.acl import can_access_document

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, detail="Document not found")

    if not can_access_document(current_user.role, current_user.department, doc.department, doc.confidentiality):
        raise HTTPException(403, detail="Access denied for this document")

    chunks = (
        db.query(ChunkRecord)
        .filter(ChunkRecord.document_id == doc_id)
        .order_by(ChunkRecord.chunk_index.asc())
        .all()
    )
    content = "\n\n".join(c.text for c in chunks) or doc.summary or ""
    return DocumentDetailOut(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        department=doc.department,
        confidentiality=doc.confidentiality,
        file_type=doc.file_type,
        file_size=doc.file_size,
        chunk_count=doc.chunk_count,
        pii_types_redacted=doc.pii_types_redacted or [],
        entities=doc.entities or [],
        summary=doc.summary,
        is_superseded=doc.is_superseded,
        superseded_by=doc.superseded_by,
        processing_status=doc.processing_status or "completed",
        created_at=str(doc.created_at),
        content=content,
        chunks=[
            DocumentChunkOut(
                id=c.id,
                chunk_index=c.chunk_index,
                page_number=c.page_number or 1,
                heading_context=c.heading_context or "",
                text=c.text,
            )
            for c in chunks
        ],
    )


@router.post("/{doc_id}/reprocess")
def reprocess_document(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("manager")),
):
    """Re-extract text, re-chunk, re-embed, and re-index an existing document."""
    from app.retrieval.acl import can_upload_document

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, detail="Document not found")
    if not can_upload_document(current_user.role, current_user.department, doc.department, doc.confidentiality):
        raise HTTPException(403, detail="Insufficient permissions to reprocess this document")
    try:
        updated = get_pipeline().reprocess(doc, db)
        return {
            "id": updated.id,
            "filename": updated.filename,
            "chunks": updated.chunk_count,
            "processing_status": updated.processing_status,
        }
    except FileNotFoundError as exc:
        raise HTTPException(404, detail=str(exc))
    except Exception as exc:
        log.error("reprocess_failed", doc_id=doc_id, error=str(exc))
        raise HTTPException(500, detail=str(exc))


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, detail="Document not found")

    # Remove chunks from indexes
    chunks = db.query(ChunkRecord).filter(ChunkRecord.document_id == doc_id).all()
    chunk_ids = [c.id for c in chunks]
    if chunk_ids:
        from app.retrieval.bm25 import get_bm25_index
        from app.retrieval.vector_store import get_vector_store

        get_vector_store().delete(chunk_ids)
        get_bm25_index().remove_documents(chunk_ids)

    # Remove uploaded physical file if stored in UPLOAD_DIR
    if doc.storage_path:
        try:
            stored = Path(doc.storage_path).resolve()
            upload_root = Path(settings.UPLOAD_DIR).resolve()
            if upload_root in stored.parents:
                stored.unlink(missing_ok=True)
        except Exception as exc:
            log.warning("file_cleanup_failed", error=str(exc))

    db.query(ChunkRecord).filter(ChunkRecord.document_id == doc_id).delete()
    db.delete(doc)
    db.commit()
