# Evaluation Results (eval-2026-12-14 16:55 UTC)

- **Dataset size:** 55 labeled queries
- **LLM provider:** `ExtractiveLLM`
- **Embedding model:** `BAAI/bge-small-en-v1.5`
- **Run duration:** 14.72s

## Retrieval Ablation

| Method | Precision@1 | Precision@5 | Recall@1 | Recall@5 | Recall@10 | MRR | nDCG@5 | Avg Latency (ms) |
|--------|-------------|-------------|----------|----------|-----------|-----|--------|------------------|
| bm25_only | 0.889 | 0.200 | 0.889 | 1.000 | 1.000 | 0.944 | 0.959 | 0.2 |
| dense_only | 0.917 | 0.200 | 0.917 | 1.000 | 1.000 | 0.958 | 0.969 | 19.3 |
| hybrid | 0.944 | 0.200 | 0.944 | 1.000 | 1.000 | 0.972 | 0.980 | 19.5 |
| hybrid_rerank | 0.889 | 0.200 | 0.889 | 1.000 | 1.000 | 0.940 | 0.955 | 274.3 |

## End-to-End RAG Quality, Latency & Cost

| Metric | Value |
|--------|-------|
| Answer Relevance (Cosine Sim) | 0.772 |
| Expected Fact Match Rate | 78.8% |
| Faithfulness | 0.976 |
| Grounded Rate | 88.9% |
| Abstention Precision | 0.786 |
| Abstention Recall | 1.000 |
| Avg Response Latency | 88.6 ms |
| P95 Response Latency | 286.2 ms |
| Total Tokens (Prompt + Completion) | 18,116 (15,388 + 2,728) |
| Estimated API Cost (Actual) | $0.000000 |
| Cloud Reference Cost (GPT-4o-mini eq.) | $0.003945 |

## Security: Access Control Leakage

| Metric | Value |
|--------|-------|
| Access-control tests | 8 |
| Leaks detected | 0 |
| Leakage rate | **0.0%** |
