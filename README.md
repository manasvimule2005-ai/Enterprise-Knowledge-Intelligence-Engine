# Enterprise Knowledge Intelligence Engine

> A permission-aware, agentic RAG platform engineered for enterprise compliance, zero confidential data leakage, verified citation grounding, and cloud-ready deployment.

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)
![React](https://img.shields.io/badge/React-19-61DAFB.svg)
![Vite](https://img.shields.io/badge/Vite-8-646CFF.svg)
![Security](https://img.shields.io/badge/Leakage_Rate-0.0%25_Verified-success.svg)

---

## 1. Problem Statement

Enterprise internal knowledge is fragmented across policies, runbooks, compensation tables, and executive minutes. Naive RAG architectures fail in three critical dimensions:
1. **Confidential Leakage:** Lower-tier employees retrieve or infer restricted salary bands, board minutes, or cross-department confidential documents.
2. **Hallucination & Ungrounded Claims:** Answers sound confident without verifiable evidence or page-level citations.
3. **Privacy & Injection Risks:** PII (SSNs, phone numbers, emails) and prompt-injection payloads pollute vector indexes and LLM contexts.

The **Enterprise Knowledge Intelligence Engine** solves all three with pre-ranking RBAC/ABAC filtering, PII redaction, document prompt-injection sanitization, `<document_data>` context isolation, grounding verification, and an automated 55-query evaluation harness.

---

## 2. Architecture & Technology Stack

```mermaid
flowchart TD
    Client["React 19 Frontend (Vite + TypeScript + Tailwind)"] -->|JWT Bearer + Query| API["FastAPI Gateway"]
    API -->|1. Sanitize & JWT Verify| ACL["RBAC / ABAC Guard"]
    API -->|2. Permission-Scoped Lookup| SC["Semantic Cache"]

    subgraph AgenticLoop ["Agentic RAG Orchestration"]
        Intent["Query Intent Router"]
        Planner["Query Decomposer"]
        Retriever["Hybrid Retrieval (BGE Dense + BM25)"]
        Fusion["Reciprocal Rank Fusion (RRF)"]
        Reranker["Cross-Encoder Reranker (ms-marco)"]
        Coverage["Evidence Sufficiency Check"]
        Generator["Grounded Synthesizer (Extractive / Ollama / OpenAI-Compat)"]
        NLI["Grounding & Faithfulness Guard"]
    end

    API --> AgenticLoop

    subgraph Storage ["Persistence & Indexing"]
        Qdrant[("Qdrant Vector DB (Local / Server)")]
        BM25[("BM25 Index (ACL Filtered)")]
        SQL[("SQLite / PostgreSQL (SQLAlchemy + Alembic)")]
    end

    Retriever -->|Pre-Filter Dept & Level| Qdrant
    Retriever -->|Pre-Filter Dept & Level| BM25
    Retriever --> Fusion --> Reranker --> Coverage
    Coverage -->|Sufficient| Generator --> NLI --> API
    Coverage -->|Insufficient| Abstain["Deterministic Abstain"]
    API -->|Audit + Chat History| SQL
```

| Layer | Technology |
|---|---|
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy, Alembic |
| **Document Parsing** | PyMuPDF (`pymupdf`), `python-docx`, Tesseract OCR fallback |
| **Embeddings & Reranking** | `BAAI/bge-small-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L-6-v2`, `rank-bm25` |
| **Vector Store** | Qdrant (persistent local disk or Qdrant server) with in-memory test fallback |
| **LLM Providers** | `ExtractiveLLM` (offline CPU fallback), Ollama, OpenAI-compatible APIs |
| **Security & Auth** | JWT (`python-jose`), `bcrypt` password hashing, rate limiting, PII & injection filtering |
| **Frontend** | React 19, TypeScript, Vite 8, Tailwind CSS, Lucide Icons |
| **Observability** | Structured JSON logging, request IDs, Prometheus `/metrics`, `/health` |

---

## 3. Verified Evaluation Results

Measured empirically via `eval/run_eval.py` (`eval-2026-12-14 16:51 UTC`) over **55 labeled enterprise Q/A pairs** using `BAAI/bge-small-en-v1.5` and `ExtractiveLLM`:

### 3.1 Retrieval Ablation

| Method | Precision@1 | Precision@5 | Recall@1 | Recall@5 | Recall@10 | MRR | nDCG@5 | Avg Latency |
|---|---|---|---|---|---|---|---|---|
| **BM25 Only** | 0.889 | 0.200 | 0.889 | 1.000 | 1.000 | 0.944 | 0.959 | 0.3 ms |
| **Dense Only** | 0.917 | 0.200 | 0.917 | 1.000 | 1.000 | 0.958 | 0.969 | 24.5 ms |
| **Hybrid (RRF)** | **0.944** | 0.200 | **0.944** | **1.000** | **1.000** | **0.972** | **0.980** | 24.8 ms |
| **Hybrid + Rerank** | 0.889 | 0.200 | 0.889 | **1.000** | **1.000** | 0.940 | 0.955 | 378.0 ms |

### 3.2 End-to-End RAG Quality, Latency, Cost & Security

| Metric | Measured Value |
|---|---|
| **Answer Relevance (Cosine Sim)** | `0.772` |
| **Expected Fact Match Rate** | `78.8%` |
| **Faithfulness** | `0.976` |
| **Grounded Rate** | `88.9%` |
| **Abstention Precision / Recall** | `0.786` / `1.000` |
| **Avg / P95 Response Latency** | `102.3 ms` / `371.8 ms` |
| **Token Usage (55-query run)** | `18,116` (`15,388` prompt + `2,728` completion) |
| **Estimated API Cost** | `$0.000000` (local) / `$0.003945` (GPT-4o-mini eq.) |
| **Access-Control Leakage Rate** | **`0.0%`** (`0 / 8` unauthorized attempts leaked) |

---

## 4. Key Features

- **Document Management & Processing:** Upload PDF, DOCX, TXT, MD, and HTML with page-number preservation, PII redaction, duplicate detection, entity extraction, document detail inspection, reprocessing, and deletion.
- **Role-Based & Document-Level ACLs:** `employee`, `manager`, and `admin` permissions enforced on every document and retrieval query (`public`, `internal`, `confidential`, `restricted` + department isolation).
- **Agentic RAG Chat with History:** Real-time SSE streaming, multi-turn conversation persistence, follow-up suggestions, expandable source citation cards with page numbers, agent trace timeline, and thumbs-up/down feedback.
- **Evaluation & Ablation Dashboard:** Persistent `eval_runs` storage, interactive comparison charts, run history selector, and per-question breakdown.
- **Admin Governance:** Query audit trail, KMeans knowledge-gap clustering, and semantic policy contradiction alerts.

---

## 5. Setup & Local Development

### Prerequisites
- Python 3.11+
- Node.js 20+
- Optional: Docker & Docker Compose, Ollama, or an OpenAI-compatible API key

### Quickstart

```bash
# 1. Clone and configure environment
git clone <your-repo-url>
cd enterprise-knowledge-engine
cp .env.example .env

# 2. Install backend dependencies
cd backend
python -m pip install -r requirements.txt -r requirements-test.txt

# 3. Build frontend (served by FastAPI in production, or run Vite dev server separately)
cd ../frontend
npm install
npm run build

# 4. Start unified backend + built frontend
cd ../backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
# Open http://localhost:8000
```

For hot-reload frontend development, run `npm run dev` in `frontend/` (http://localhost:5173).

### Demo Accounts (Seeded on Startup)

| Role | Email | Password | Access Scope |
|---|---|---|---|
| **Employee** | `employee@acme.com` | `employee123` | `public` + `internal` in `engineering` & `general` |
| **Manager** | `manager@acme.com` | `manager123` | Up to `confidential` in `engineering` & `general` |
| **Admin** | `admin@acme.com` | `admin123` | All tiers (including `restricted`) & all departments |

---

## 6. Environment Configuration

See [`.env.example`](.env.example) for all supported variables:

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | *(change in prod)* | JWT signing secret (min 32 chars in production) |
| `DATABASE_URL` | `sqlite:///./eke.db` | SQLite for local dev or PostgreSQL URL for production |
| `USE_IN_MEMORY_VECTOR` | `true` / `false` | Set `false` to persist vectors in local Qdrant or `QDRANT_URL` |
| `QDRANT_URL` | *(empty)* | External Qdrant URL (e.g. `http://qdrant:6333`); empty uses local disk |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Sentence-Transformers embedding model |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder reranker model |
| `LLM_PROVIDER` | `extractive` | `extractive`, `ollama`, `openai_compat`, or `auto` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL when `LLM_PROVIDER=ollama` |
| `OPENAI_API_KEY` | *(empty)* | API key when `LLM_PROVIDER=openai_compat` |
| `CORS_ORIGINS` | `["http://localhost:5173", "http://localhost:3000"]` | Allowed CORS origins |
| `MAX_UPLOAD_SIZE_MB` | `50` | Maximum upload file size in MB |

---

## 7. Cloud Deployment

### Option A: Single-Container Cloud PaaS (Render / Railway / Fly.io / Cloud Run)
The root [`Dockerfile`](Dockerfile) builds the React frontend and serves both the API and static UI from a single FastAPI container on `$PORT` (default `8000`):

```bash
docker build -t enterprise-knowledge-engine .
docker run -p 8000:8000 -e SECRET_KEY="your-32-char-secret" -e USE_IN_MEMORY_VECTOR=false enterprise-knowledge-engine
```

### Option B: Multi-Service Docker Compose (Postgres + Qdrant + Ollama + Nginx)

```bash
docker compose up -d --build
# Frontend: http://localhost:5173 | Backend API: http://localhost:8000
```

---

## 8. API Reference

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/auth/login` | `POST` | Public | Authenticate user and return JWT |
| `/auth/register` | `POST` | Admin | Register a new user |
| `/documents` | `POST` | Manager/Admin | Upload & index PDF, DOCX, TXT, MD, HTML |
| `/documents` | `GET` | Authenticated | List ACL-authorized documents |
| `/documents/{id}` | `GET` | Authenticated | View document metadata, summary & chunks (ACL-checked) |
| `/documents/{id}/reprocess` | `POST` | Manager/Admin | Re-extract, re-chunk, and re-index document |
| `/documents/{id}` | `DELETE` | Admin | Delete document, chunks, and vectors |
| `/documents/graph` | `GET` | Authenticated | ACL-filtered document & entity knowledge graph |
| `/ask` | `POST` | Authenticated | Synchronous agentic RAG query with citations & trace |
| `/ask/stream` | `POST` | Authenticated | SSE streaming agentic RAG query |
| `/conversations` | `GET` / `POST` | Authenticated | List or create user chat conversations |
| `/conversations/{id}` | `GET` / `DELETE` | Authenticated | Retrieve or delete conversation history |
| `/eval/latest` | `GET` | Public | Latest stored evaluation & ablation run |
| `/eval/history` | `GET` | Authenticated | List stored evaluation runs |
| `/eval/runs/{id}` | `GET` | Authenticated | Detailed per-question breakdown for a run |
| `/eval/run` | `POST` | Admin | Trigger and store a new 55-query evaluation run |
| `/admin/audit` | `GET` | Admin | Query audit log |
| `/admin/gaps` | `GET` | Admin | KMeans knowledge-gap clusters |
| `/admin/contradictions` | `GET` | Admin | Policy contradiction alerts |
| `/feedback` | `POST` | Authenticated | Submit thumbs up/down answer feedback |
| `/health` | `GET` | Public | Service health & uptime |
| `/metrics` | `GET` | Public | Prometheus metrics |

---

## 9. Testing & Evaluation

```bash
# Backend unit, integration, RBAC security, and eval API tests (69 tests)
cd backend
USE_IN_MEMORY_VECTOR=true python -m pytest tests/ -v

# Backend linter
ruff check app/ tests/

# Run 55-query evaluation harness (writes eval/results.md, eval/results.json, and DB eval_runs)
cd ..
python eval/run_eval.py

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit && npx vite build
```
