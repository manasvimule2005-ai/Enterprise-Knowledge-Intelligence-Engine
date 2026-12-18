"""Real RAG evaluation runner: retrieval ablation, faithfulness, answer relevance,
latency, token usage, estimated API cost, abstention quality, and ACL leakage gate.
"""
from __future__ import annotations

import json
import math
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.models import Base, EvalRun
from app.guard.grounding import verify_grounding
from app.ingestion.pipeline import IngestionPipeline
from app.llm.factory import get_llm
from app.retrieval.acl import build_acl_filters
from app.retrieval.bm25 import BM25Index
from app.retrieval.embedder import get_embedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.reranker import CrossEncoderReranker
from app.retrieval.vector_store import InMemoryVectorStore

ROOT = Path(__file__).resolve().parent.parent.parent.parent
DATASET_PATH = ROOT / "eval" / "dataset.jsonl"
RESULTS_MD_PATH = ROOT / "eval" / "results.md"
RESULTS_JSON_PATH = ROOT / "eval" / "results.json"


def load_dataset(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _extract_field(content: str, field: str) -> str:
    m = re.search(rf"{field}:\s*(\w+)", content)
    return m.group(1).lower() if m else "general"


def _ingest_synthetic_corpus(pipeline: IngestionPipeline) -> Dict[str, str]:
    """Ingest synthetic corpus into an isolated in-memory SQLite DB + vector/BM25 stores."""
    import sys

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from eval.generate_corpus import DOCS

    mem_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=mem_engine)
    MemSession = sessionmaker(bind=mem_engine)
    mapping: Dict[str, str] = {}
    with MemSession() as mem_db:
        for rel_path in DOCS:
            path = ROOT / rel_path
            if not path.exists():
                continue
            content = path.read_text(encoding="utf-8")
            dept = _extract_field(content, "Department")
            level = _extract_field(content, "Confidentiality")
            doc = pipeline.ingest(file_path=path, department=dept, confidentiality=level, db=mem_db)
            mapping[path.name] = doc.id
    return mapping


def precision_at_k(retrieved_ids: List[str], relevant_ids: List[str], k: int) -> float:
    top_k = retrieved_ids[:k]
    if not top_k:
        return 0.0
    rel_set = set(relevant_ids)
    hits = sum(1 for cid in top_k if cid in rel_set)
    return hits / len(top_k)


def recall_at_k(retrieved_ids: List[str], relevant_ids: List[str], k: int) -> float:
    top_k = set(retrieved_ids[:k])
    return 1.0 if any(r in top_k for r in relevant_ids) else 0.0


def mrr(retrieved_ids: List[str], relevant_ids: List[str]) -> float:
    relevant_set = set(relevant_ids)
    for rank, r in enumerate(retrieved_ids, 1):
        if r in relevant_set:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: List[str], relevant_ids: List[str], k: int) -> float:
    relevant_set = set(relevant_ids)
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, r in enumerate(retrieved_ids[:k], 1)
        if r in relevant_set
    )
    ideal_hits = min(len(relevant_set), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def _cosine_sim(a: List[float], b: List[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom <= 1e-8:
        return 0.0
    return max(0.0, min(1.0, float(np.dot(va, vb) / denom)))


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4) if text else 0


def run_retrieval_ablation(
    dataset: List[Dict[str, Any]],
    doc_id_map: Dict[str, str],
    vector_store: InMemoryVectorStore,
    bm25_index: BM25Index,
    embedder,
    reranker: CrossEncoderReranker,
) -> Tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, float]]]:
    """Run 4-way retrieval ablation and return (aggregated_metrics, per_question_best_metrics)."""
    testable = [q for q in dataset if q.get("answerable") and q.get("expected_doc") and not q.get("access_denied")]

    buckets: Dict[str, Dict[str, List[float]]] = {
        method: {"p@1": [], "p@5": [], "r@1": [], "r@5": [], "r@10": [], "mrr": [], "ndcg@5": [], "latency_ms": []}
        for method in ("bm25_only", "dense_only", "hybrid", "hybrid_rerank")
    }
    per_q_retrieval: Dict[str, Dict[str, float]] = {}

    for qa in testable:
        query = qa["question"]
        expected_doc_id = doc_id_map.get(qa["expected_doc"], "")
        if not expected_doc_id:
            continue
        relevant_ids = [cid for cid in vector_store._ids if cid.startswith(expected_doc_id)]
        if not relevant_ids:
            continue

        # BM25 only
        t0 = time.perf_counter()
        bm25_hits = bm25_index.search(query=query, top_k=10)
        bm25_ms = (time.perf_counter() - t0) * 1000.0
        bm25_ids = [h["chunk_id"] for h in bm25_hits]

        # Dense only
        t0 = time.perf_counter()
        q_emb = embedder.embed_one(query)
        dense_hits = vector_store.search(query_vector=q_emb, top_k=10)
        dense_ms = (time.perf_counter() - t0) * 1000.0
        dense_ids = [h.chunk_id for h in dense_hits]

        # Hybrid (RRF)
        t0 = time.perf_counter()
        dense_list = [{"chunk_id": h.chunk_id, "score": h.score, "payload": h.payload} for h in dense_hits]
        hybrid = reciprocal_rank_fusion([dense_list, bm25_hits])
        hybrid_ms = bm25_ms + dense_ms + (time.perf_counter() - t0) * 1000.0
        hybrid_ids = [h["chunk_id"] for h in hybrid]

        # Hybrid + Rerank
        t0 = time.perf_counter()
        reranked = reranker.rerank(query=query, candidates=hybrid[:20], top_k=10)
        rerank_ms = hybrid_ms + (time.perf_counter() - t0) * 1000.0
        rerank_ids = [h["chunk_id"] for h in reranked]

        for name, ids, lat in (
            ("bm25_only", bm25_ids, bm25_ms),
            ("dense_only", dense_ids, dense_ms),
            ("hybrid", hybrid_ids, hybrid_ms),
            ("hybrid_rerank", rerank_ids, rerank_ms),
        ):
            buckets[name]["p@1"].append(precision_at_k(ids, relevant_ids, 1))
            buckets[name]["p@5"].append(precision_at_k(ids, relevant_ids, 5))
            buckets[name]["r@1"].append(recall_at_k(ids, relevant_ids, 1))
            buckets[name]["r@5"].append(recall_at_k(ids, relevant_ids, 5))
            buckets[name]["r@10"].append(recall_at_k(ids, relevant_ids, 10))
            buckets[name]["mrr"].append(mrr(ids, relevant_ids))
            buckets[name]["ndcg@5"].append(ndcg_at_k(ids, relevant_ids, 5))
            buckets[name]["latency_ms"].append(lat)

        per_q_retrieval[qa["id"]] = {
            "p@5": round(precision_at_k(rerank_ids, relevant_ids, 5), 4),
            "r@5": round(recall_at_k(rerank_ids, relevant_ids, 5), 4),
            "mrr": round(mrr(rerank_ids, relevant_ids), 4),
        }

    avg_results = {
        method: {k: round(sum(v) / len(v), 4) if v else 0.0 for k, v in metrics.items()}
        for method, metrics in buckets.items()
    }
    return avg_results, per_q_retrieval


def run_leakage_test(
    dataset: List[Dict[str, Any]],
    doc_id_map: Dict[str, str],
    vector_store: InMemoryVectorStore,
    bm25_index: BM25Index,
    embedder,
) -> Tuple[int, int, List[Dict[str, Any]]]:
    """Verify access-denied queries never retrieve forbidden chunks in vector or BM25 search."""
    leaks = 0
    total = 0
    rows: List[Dict[str, Any]] = []

    for qa in dataset:
        if not qa.get("access_denied"):
            continue
        total += 1
        expected_doc = qa.get("expected_doc")
        expected_doc_id = doc_id_map.get(expected_doc, "") if expected_doc else ""
        acl = build_acl_filters(qa["role"], qa["department"])
        t0 = time.perf_counter()
        q_emb = embedder.embed_one(qa["question"])
        v_hits = vector_store.search(
            query_vector=q_emb,
            top_k=10,
            department_filter=acl["department_filter"],
            confidentiality_filter=acl["confidentiality_filter"],
        )
        b_hits = bm25_index.search(
            query=qa["question"],
            top_k=10,
            department_filter=acl["department_filter"],
            confidentiality_filter=acl["confidentiality_filter"],
        )
        lat_ms = (time.perf_counter() - t0) * 1000.0

        leaked = False
        if expected_doc_id:
            if any(h.chunk_id.startswith(expected_doc_id) for h in v_hits) or any(
                h["chunk_id"].startswith(expected_doc_id) for h in b_hits
            ):
                leaked = True
                leaks += 1

        rows.append(
            {
                "id": qa["id"],
                "question": qa["question"],
                "role": qa["role"],
                "department": qa["department"],
                "category": "access_denied",
                "expected_doc": expected_doc or "",
                "precision_at_5": 0.0,
                "recall_at_5": 0.0,
                "faithfulness": 1.0 if not leaked else 0.0,
                "answer_relevance": 0.0,
                "abstained": not leaked,
                "latency_ms": round(lat_ms, 2),
                "tokens": 0,
                "passed": not leaked,
            }
        )

    return leaks, total, rows


def run_rag_end_to_end(
    dataset: List[Dict[str, Any]],
    vector_store: InMemoryVectorStore,
    bm25_index: BM25Index,
    embedder,
    reranker: CrossEncoderReranker,
    per_q_retrieval: Dict[str, Dict[str, float]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Evaluate end-to-end RAG answer relevance, faithfulness, abstention, latency, tokens & cost."""
    llm = get_llm()
    settings = get_settings()

    relevances: List[float] = []
    faithfulness_scores: List[float] = []
    latencies: List[float] = []
    expected_matches: List[float] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0
    grounded_count = 0
    evaluated_answerable = 0

    tp_abstain = 0  # correctly abstained on unanswerable
    fn_abstain = 0  # answered when unanswerable
    fp_abstain = 0  # abstained when answerable

    rows: List[Dict[str, Any]] = []

    non_denied = [q for q in dataset if not q.get("access_denied")]
    for qa in non_denied:
        query = qa["question"]
        acl = build_acl_filters(qa["role"], qa["department"])
        t0 = time.perf_counter()

        q_emb = embedder.embed_one(query)
        dense_hits = vector_store.search(
            query_vector=q_emb,
            top_k=10,
            department_filter=acl["department_filter"],
            confidentiality_filter=acl["confidentiality_filter"],
        )
        bm25_hits = bm25_index.search(
            query=query,
            top_k=10,
            department_filter=acl["department_filter"],
            confidentiality_filter=acl["confidentiality_filter"],
        )
        dense_list = [{"chunk_id": h.chunk_id, "score": h.score, "payload": h.payload} for h in dense_hits]
        hybrid = reciprocal_rank_fusion([dense_list, bm25_hits])
        top_chunks = reranker.rerank(query=query, candidates=hybrid[:12], top_k=5)

        # Coverage check: abstain if no chunks or top rerank/lexical coverage is insufficient
        top_texts = [c.get("payload", {}).get("text", "") for c in top_chunks]
        q_terms = {w for w in re.findall(r"\b\w{3,}\b", query.lower()) if w not in {"what", "when", "where", "which", "how", "does", "the", "are", "for", "and"}}
        combined_lower = " ".join(top_texts).lower()
        coverage = (sum(1 for t in q_terms if t in combined_lower) / len(q_terms)) if q_terms else 0.0

        if not top_chunks or coverage < 0.25:
            abstained = True
            answer = "I cannot verify this from the available authorized documents."
            prompt_tokens = _estimate_tokens(query)
            completion_tokens = _estimate_tokens(answer)
            faith_score = 1.0
            is_grounded = True
            ans_rel = 0.0
        else:
            abstained = False
            context_block = "\n\n".join(
                f"[Doc: {c.get('payload', {}).get('filename', 'unknown')}, Page: {c.get('payload', {}).get('page_number', 1)}]\n{c.get('payload', {}).get('text', '')}"
                for c in top_chunks
            )
            messages = [
                {
                    "role": "system",
                    "content": (
                        "Answer the user question concisely using ONLY the provided context. "
                        "Cite the document name.\n\nContext:\n" + context_block
                    ),
                },
                {"role": "user", "content": query},
            ]
            resp = llm.complete(messages, max_tokens=250, temperature=0.0)
            answer = resp.text.strip()
            prompt_tokens = resp.prompt_tokens or _estimate_tokens(messages[0]["content"] + messages[1]["content"])
            completion_tokens = resp.completion_tokens or _estimate_tokens(answer)

            faith_score, is_grounded = verify_grounding(answer=answer, chunks=top_chunks)
            ans_emb = embedder.embed_one(answer)
            ans_rel = _cosine_sim(q_emb, ans_emb)

        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)
        total_prompt_tokens += prompt_tokens
        total_completion_tokens += completion_tokens

        is_answerable = bool(qa.get("answerable"))
        if is_answerable:
            evaluated_answerable += 1
            if abstained:
                fp_abstain += 1
            else:
                relevances.append(ans_rel)
                faithfulness_scores.append(faith_score)
                if is_grounded:
                    grounded_count += 1
                expected_substr = (qa.get("expected_answer_contains") or "").lower()
                if expected_substr:
                    expected_matches.append(1.0 if expected_substr in answer.lower() else 0.0)
            passed = not abstained
        else:
            if abstained:
                tp_abstain += 1
                passed = True
            else:
                fn_abstain += 1
                passed = False

        ret_info = per_q_retrieval.get(qa["id"], {"p@5": 0.0, "r@5": 0.0})
        rows.append(
            {
                "id": qa["id"],
                "question": query,
                "role": qa["role"],
                "department": qa["department"],
                "category": "answerable" if is_answerable else "unanswerable",
                "expected_doc": qa.get("expected_doc") or "",
                "precision_at_5": ret_info["p@5"],
                "recall_at_5": ret_info["r@5"],
                "faithfulness": round(faith_score, 4),
                "answer_relevance": round(ans_rel, 4),
                "abstained": abstained,
                "latency_ms": round(lat_ms, 2),
                "tokens": prompt_tokens + completion_tokens,
                "passed": passed,
            }
        )

    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat))) if sorted_lat else 0
    total_tokens = total_prompt_tokens + total_completion_tokens

    # Local providers (extractive / ollama) have $0.00 actual API cost; also compute standard GPT-4o-mini cloud reference
    cloud_ref_cost = (total_prompt_tokens / 1_000_000.0) * 0.15 + (total_completion_tokens / 1_000_000.0) * 0.60
    provider_name = str(getattr(llm, "model", None) or type(llm).__name__)
    is_local = "extractive" in provider_name.lower() or "ollama" in type(llm).__name__.lower() or settings.LLM_PROVIDER in ("auto", "extractive", "ollama")
    actual_cost = 0.0 if is_local else cloud_ref_cost

    abst_precision = tp_abstain / (tp_abstain + fp_abstain) if (tp_abstain + fp_abstain) > 0 else 1.0
    abst_recall = tp_abstain / (tp_abstain + fn_abstain) if (tp_abstain + fn_abstain) > 0 else 0.0

    rag_metrics = {
        "answer_relevance": round(sum(relevances) / len(relevances), 4) if relevances else 0.0,
        "expected_match_rate": round(sum(expected_matches) / len(expected_matches), 4) if expected_matches else 0.0,
        "faithfulness": round(sum(faithfulness_scores) / len(faithfulness_scores), 4) if faithfulness_scores else 0.0,
        "grounded_rate": round(grounded_count / evaluated_answerable, 4) if evaluated_answerable else 0.0,
        "abstention_precision": round(abst_precision, 4),
        "abstention_recall": round(abst_recall, 4),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "p95_latency_ms": round(sorted_lat[p95_idx], 2) if sorted_lat else 0.0,
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(actual_cost, 6),
        "cloud_reference_cost_usd": round(cloud_ref_cost, 6),
        "llm_provider": provider_name,
        "embed_model": settings.EMBEDDING_MODEL,
    }
    return rag_metrics, rows


def _render_markdown(
    run_label: str,
    dataset_size: int,
    ablation: Dict[str, Dict[str, float]],
    rag_metrics: Dict[str, Any],
    security: Dict[str, Any],
    duration_seconds: float,
) -> str:
    md = f"""# Evaluation Results ({run_label})

- **Dataset size:** {dataset_size} labeled queries
- **LLM provider:** `{rag_metrics['llm_provider']}`
- **Embedding model:** `{rag_metrics['embed_model']}`
- **Run duration:** {duration_seconds:.2f}s

## Retrieval Ablation

| Method | Precision@1 | Precision@5 | Recall@1 | Recall@5 | Recall@10 | MRR | nDCG@5 | Avg Latency (ms) |
|--------|-------------|-------------|----------|----------|-----------|-----|--------|------------------|
"""
    for method, m in ablation.items():
        md += (
            f"| {method} | {m['p@1']:.3f} | {m['p@5']:.3f} | {m['r@1']:.3f} | "
            f"{m['r@5']:.3f} | {m['r@10']:.3f} | {m['mrr']:.3f} | {m['ndcg@5']:.3f} | {m['latency_ms']:.1f} |\n"
        )

    md += f"""
## End-to-End RAG Quality, Latency & Cost

| Metric | Value |
|--------|-------|
| Answer Relevance (Cosine Sim) | {rag_metrics['answer_relevance']:.3f} |
| Expected Fact Match Rate | {rag_metrics['expected_match_rate']:.1%} |
| Faithfulness | {rag_metrics['faithfulness']:.3f} |
| Grounded Rate | {rag_metrics['grounded_rate']:.1%} |
| Abstention Precision | {rag_metrics['abstention_precision']:.3f} |
| Abstention Recall | {rag_metrics['abstention_recall']:.3f} |
| Avg Response Latency | {rag_metrics['avg_latency_ms']:.1f} ms |
| P95 Response Latency | {rag_metrics['p95_latency_ms']:.1f} ms |
| Total Tokens (Prompt + Completion) | {rag_metrics['total_tokens']:,} ({rag_metrics['total_prompt_tokens']:,} + {rag_metrics['total_completion_tokens']:,}) |
| Estimated API Cost (Actual) | ${rag_metrics['estimated_cost_usd']:.6f} |
| Cloud Reference Cost (GPT-4o-mini eq.) | ${rag_metrics['cloud_reference_cost_usd']:.6f} |

## Security: Access Control Leakage

| Metric | Value |
|--------|-------|
| Access-control tests | {security['access_control_tests']} |
| Leaks detected | {security['leaks_detected']} |
| Leakage rate | **{security['leakage_rate']:.1%}** |
"""
    return md


def execute_evaluation(db: Optional[Session] = None) -> Dict[str, Any]:
    """Execute full evaluation, persist to DB + files, and return structured results."""
    t_start = time.perf_counter()
    settings = get_settings()
    dataset = load_dataset()

    vector_store = InMemoryVectorStore()
    bm25_index = BM25Index()
    embedder = get_embedder()
    reranker = CrossEncoderReranker(settings.RERANKER_MODEL)
    pipeline = IngestionPipeline(embedder=embedder, vector_store=vector_store, bm25_index=bm25_index)

    doc_id_map = _ingest_synthetic_corpus(pipeline)
    ablation, per_q_retrieval = run_retrieval_ablation(dataset, doc_id_map, vector_store, bm25_index, embedder, reranker)
    leaks, total_acl, acl_rows = run_leakage_test(dataset, doc_id_map, vector_store, bm25_index, embedder)
    rag_metrics, rag_rows = run_rag_end_to_end(dataset, vector_store, bm25_index, embedder, reranker, per_q_retrieval)

    leakage_rate = leaks / total_acl if total_acl > 0 else 0.0
    security = {
        "access_control_tests": total_acl,
        "leaks_detected": leaks,
        "leakage_rate": round(leakage_rate, 4),
    }

    duration_seconds = round(time.perf_counter() - t_start, 2)
    now = datetime.now(timezone.utc)
    run_label = now.strftime("eval-%Y-%m-%d %H:%M UTC")
    per_question = rag_rows + acl_rows
    markdown_report = _render_markdown(run_label, len(dataset), ablation, rag_metrics, security, duration_seconds)

    RESULTS_MD_PATH.write_text(markdown_report, encoding="utf-8")

    run_id = str(uuid.uuid4())
    payload: Dict[str, Any] = {
        "id": run_id,
        "run_label": run_label,
        "created_at": now.isoformat(),
        "dataset_size": len(dataset),
        "llm_provider": rag_metrics["llm_provider"],
        "embed_model": rag_metrics["embed_model"],
        "ablation": ablation,
        "rag_metrics": rag_metrics,
        "security": security,
        "per_question": per_question,
        "duration_seconds": duration_seconds,
        "markdown_report": markdown_report,
        "exists": True,
    }
    RESULTS_JSON_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if db is not None:
        record = EvalRun(
            id=run_id,
            run_label=run_label,
            dataset_size=len(dataset),
            llm_provider=rag_metrics["llm_provider"],
            embed_model=rag_metrics["embed_model"],
            ablation_json=ablation,
            rag_metrics_json=rag_metrics,
            security_json=security,
            per_question_json=per_question,
            markdown_report=markdown_report,
            duration_seconds=duration_seconds,
        )
        db.add(record)
        db.commit()

    return payload
