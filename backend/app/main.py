"""FastAPI application entry point."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import admin, ask, auth, conversations, documents, eval, feedback, metrics
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import configure_logging, get_logger, set_request_id
from app.db.session import init_db

settings = get_settings()
configure_logging(settings.LOG_LEVEL)
log = get_logger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    set_request_id(rid)
    start = time.monotonic()
    response = await call_next(request)
    elapsed = (time.monotonic() - start) * 1000
    response.headers["X-Request-ID"] = rid
    response.headers["X-Latency-Ms"] = f"{elapsed:.1f}"
    return response


# Routers
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(conversations.router)
app.include_router(admin.router)
app.include_router(feedback.router)
app.include_router(eval.router)
app.include_router(metrics.router)


@app.on_event("startup")
async def startup():
    log.info("app_startup", version=settings.APP_VERSION)
    init_db()
    _seed_demo_users()
    _seed_demo_documents()


def _seed_demo_users() -> None:
    """Create default demo users if the DB is empty."""
    from app.core.security import hash_password
    from app.db.models import User
    from app.db.session import db_session

    with db_session() as db:
        if db.query(User).count() == 0:
            log.info("seeding_demo_users")
            users = [
                User(id="admin-001", email="admin@acme.com", hashed_password=hash_password("admin123"), role="admin", department="it"),
                User(id="mgr-001", email="manager@acme.com", hashed_password=hash_password("manager123"), role="manager", department="engineering"),
                User(id="emp-001", email="employee@acme.com", hashed_password=hash_password("employee123"), role="employee", department="engineering"),
                User(id="hr-001", email="hr@acme.com", hashed_password=hash_password("hr123"), role="employee", department="hr"),
                User(id="fin-001", email="finance@acme.com", hashed_password=hash_password("finance123"), role="employee", department="finance"),
            ]
            for u in users:
                db.add(u)


def _seed_demo_documents() -> None:
    """Ingest synthetic knowledge base if DB is empty, or reload in-memory indexes from DB."""
    from app.db.models import ChunkRecord, Document
    from app.db.session import db_session
    from app.ingestion.pipeline import get_pipeline
    from app.retrieval.bm25 import get_bm25_index
    from app.retrieval.embedder import get_embedder
    from app.retrieval.vector_store import get_vector_store

    with db_session() as db:
        if db.query(Document).count() > 0:
            store = get_vector_store()
            chunks = db.query(ChunkRecord).all()
            doc_names = {d.id: d.filename for d in db.query(Document).all()}
            if chunks:
                if store.count() == 0:
                    log.info("reloading_vector_index", chunk_count=len(chunks))
                    embedder = get_embedder()
                    embeddings = embedder.embed([c.text for c in chunks])
                    for c, emb in zip(chunks, embeddings):
                        store.upsert(
                            chunk_id=c.id,
                            embedding=emb,
                            payload={
                                "text": c.text,
                                "heading_context": c.heading_context,
                                "document_id": c.document_id,
                                "filename": doc_names.get(c.document_id, ""),
                                "department": c.department,
                                "confidentiality": c.confidentiality,
                                "chunk_index": c.chunk_index,
                                "page_number": c.page_number,
                            },
                        )
                log.info("reloading_bm25_index", chunk_count=len(chunks))
                get_bm25_index().add_documents(
                    ids=[c.id for c in chunks],
                    texts=[c.text for c in chunks],
                    payloads=[
                        {
                            "document_id": c.document_id,
                            "filename": doc_names.get(c.document_id, ""),
                            "department": c.department,
                            "confidentiality": c.confidentiality,
                            "page_number": c.page_number,
                        }
                        for c in chunks
                    ],
                )
            return

        synthetic_dir = Path(__file__).parent.parent.parent / "data" / "synthetic"
        if not synthetic_dir.exists():
            return

        log.info("seeding_demo_documents")
        pipeline = get_pipeline()
        for f in synthetic_dir.glob("*.txt"):
            content = f.read_text(encoding="utf-8")
            dept = "general"
            level = "internal"
            for line in content.split("\n")[:5]:
                if "Department:" in line:
                    parts = line.split("|")
                    for p in parts:
                        if "Department:" in p:
                            dept = p.split(":")[-1].strip().lower()
                        if "Confidentiality:" in p:
                            level = p.split(":")[-1].strip().lower()
            try:
                pipeline.ingest(
                    file_path=f,
                    department=dept,
                    confidentiality=level,
                    db=db,
                    uploaded_by="admin-001",
                )
            except Exception as exc:
                log.warning("seed_doc_failed", file=f.name, error=str(exc))


# Serve built React frontend from the same origin (single unified URL)
_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    _assets_dir = _FRONTEND_DIST / "assets"
    if _assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        candidate = _FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_FRONTEND_DIST / "index.html"))
