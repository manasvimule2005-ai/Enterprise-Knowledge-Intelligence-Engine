# Enterprise Knowledge Intelligence Engine — Architecture Specification

## 1. System Overview

The **Enterprise Knowledge Intelligence Engine** is a permission-aware, agentic RAG platform engineered for zero confidential data leakage, verified grounding, and enterprise compliance.

```mermaid
flowchart TD
    User["Client (React / Browser)"] -->|JWT Bearer + Query| API["FastAPI Gateway"]
    API -->|1. Sanitize & Auth| Sec["Security & ACL Middleware"]
    API -->|2. Check Cache| SC["Permission-Scoped Semantic Cache"]
    
    subgraph AgenticLoop ["Agentic RAG Orchestration"]
        Planner["Query Planner & Decomposer"]
        Retriever["Hybrid Retriever (Dense + BM25)"]
        Coverage["Evidence Sufficiency Checker"]
        Reformulator["Adaptive Query Reformulator"]
        Generator["Grounded Answer Synthesizer"]
        Verifier["NLI Grounding & Faithfulness Guard"]
    end
    
    API --> AgenticLoop
    
    subgraph StorageLayer ["Storage & Indexing Layer"]
        Qdrant[("Qdrant Vector DB (Payload Filtered)")]
        BM25[("BM25 Index (ACL Scoped)")]
        Postgres[("Relational DB (Audit & Metadata)")]
    end
    
    Retriever -->|Pre-Filter by Role & Dept| Qdrant
    Retriever -->|Pre-Filter by Role & Dept| BM25
    Retriever -->|Reciprocal Rank Fusion| RRF["RRF Merger"]
    RRF --> CrossEncoder["Cross-Encoder Reranker"]
    CrossEncoder --> Coverage
    
    Generator --> Verifier
    Verifier -->|Entailment Verification| API
    API -->|Async Log| Postgres
```

---

## 2. Security & Access Control (RBAC/ABAC)

### 2.1 The Cardinal Rule: Pre-Filtering Over Post-Filtering
In naive enterprise RAG architectures, documents are retrieved without filters and filtered after generation. This introduces catastrophic risks:
1. **Confidential Embedding Leaks:** Private embeddings pollute dense clusters, skewing neighbor calculations.
2. **Context Window Contamination:** Unauthorized context leaks into model completions.
3. **Cache Bleed:** Cached completions for managers leak to employees.

**Our Invariant:**
All permission restrictions (department match and confidentiality level ceiling) are compiled into the vector and lexical index query filters **before ranking**:
- In **Qdrant**: Nested payload filters `{"must": [{"key": "department", "match": ...}, {"key": "confidentiality", "match": ...}]}`.
- In **BM25**: Candidate tokens are scored strictly across documents within the user's authorized partition.

### 2.2 Confidentiality Hierarchy
| Tier | Access Permissions | Example Documents |
|---|---|---|
| `public` | All roles, all departments | Brand guidelines, press releases |
| `internal` | All verified employees in department | Team runbooks, vacation policies, expense rules |
| `confidential` | Managers and Admins only | Salary bands, performance calibrations, M&A prep |
| `restricted` | CISO / Admin with explicit approval | Board meeting minutes, secret keys, legal audits |

---

## 3. Ingestion Pipeline & Privacy

```mermaid
flowchart LR
    File["Doc (PDF, DOCX, TXT, HTML)"] --> Parser["Layout-Aware Parser"]
    Parser -->|OCR Fallback| OCR["Tesseract OCR"]
    Parser --> PII["Presidio / Regex PII Engine"]
    PII -->|Redacted Text + Types| Chunker["Sentence-Aware Overlapping Chunker"]
    Chunker --> Embedder["BGE-Small Embedder"]
    Embedder --> Indexer["Qdrant & BM25 Indexing"]
    Indexer --> SQL["SQL Metadata & Audit Log"]
```

1. **Layout-Aware Extraction:** Splits headers, tables, and paragraphs cleanly using PyMuPDF and python-docx. Scanned pages trigger Tesseract OCR.
2. **PII Redaction Guarantee:** Microsoft Presidio and regex masks phone numbers, SSNs, credit cards, emails, and passport IDs before indexing. PII types detected are cataloged per document for compliance audits.
3. **Heading Context Propagation:** Every text chunk retains its parent heading context (e.g. `[Heading: Password Requirements]`), preventing semantic disorientation during retrieval.

---

## 4. Agentic RAG Loop

Unlike static single-shot retrieval, the agent employs a reactive feedback loop:
1. **Plan & Decompose:** Complex multi-part queries (e.g., "Compare the old and new vacation policies") are split into targeted sub-questions.
2. **Retrieve:** Sub-questions are executed against the hybrid retrieval pool.
3. **Verify Evidence Sufficiency:** Computes lexical and semantic overlap between the query and candidate passages.
4. **Adaptive Reformulation:** If coverage is below 0.3, the query is expanded with semantic synonyms and re-queried once.
5. **Abstain Decision:** If coverage remains under 0.1, the engine safely **abstains** (`"I do not have sufficient information to answer this question"`) rather than hallucinating.
6. **NLI Grounding Verification:** Deconstructs generated answers into atomic sentences and verifies entailment against source chunks using a cross-encoder NLI model. Unsupported sentences are flagged or excised.

---

## 5. Scaling to 10M+ Documents

### 5.1 Distributed Sharding & Clustering
- **Vector Partitioning:** Shard Qdrant collections by tenant or department using consistent hashing on tenant IDs.
- **HNSW Index Parameters:** Configure `m=16`, `ef_construct=128`, and scalar quantization (INT8) to reduce RAM by 75% while retaining 99% Recall@10.
- **BM25 Inverted Index:** Scale with Elasticsearch or OpenSearch cluster partitioned on department keys.

### 5.2 Async Ingestion Queue
```mermaid
flowchart LR
    Upload["Document Upload"] --> S3["Object Storage (S3 / MinIO)"]
    Upload --> Queue["Celery / RabbitMQ / Kafka"]
    Queue --> Worker1["Ingestion Worker 1"]
    Queue --> Worker2["Ingestion Worker 2"]
    Worker1 --> Qdrant[("Qdrant Cluster")]
    Worker2 --> Postgres[("Postgres Cluster")]
```
Document parsing, PII redaction, and embedding computation are offloaded to an asynchronous distributed worker pool (Celery/RabbitMQ) with backpressure monitoring.

### 5.3 Permission-Scoped Semantic Cache
- Caches query embedding and answer pairs keyed by `sha256(role:department)`.
- Cosine similarity threshold >= 0.92 delivers sub-10ms response times for repeated queries without risk of cross-privilege cache poisoning.

---

## 6. Failure Modes & Mitigations

| Failure Mode | Impact | Mitigation Strategy |
|---|---|---|
| External LLM outage (e.g. Ollama down) | Queries fail or timeout | Automatic fallthrough to internal extractive synthesizer |
| Docker / Qdrant daemon unreachable | Vector search broken | In-memory vector store fallback with zero external dependencies |
| Model hallucination on missing data | Incorrect answers delivered | Coverage thresholding (<0.1) triggers deterministic abstention |
| Prompt injection in ingested document | System prompt override | Documents treated as untrusted text strings; input sanitization strips control tags |
| Corrupt or scanned PDF uploaded | Empty text extraction | PyMuPDF extracts raster images and feeds Tesseract OCR pipeline |
