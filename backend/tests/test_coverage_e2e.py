"""Comprehensive unit and end-to-end tests covering ingestion, analytics, LLMs, and streaming."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Parsers tests
# ---------------------------------------------------------------------------

class TestParsers:
    def test_parse_txt_and_md_and_html(self, tmp_path: Path):
        from app.ingestion.parsers import parse_document

        txt = tmp_path / "sample.txt"
        txt.write_text("Hello world. Second sentence.", encoding="utf-8")
        assert len(parse_document(txt)) == 1

        md = tmp_path / "sample.md"
        md.write_text("# Section One\nContent A.\n## Section Two\nContent B.", encoding="utf-8")
        assert len(parse_document(md)) >= 2

        html = tmp_path / "sample.html"
        html.write_text("<html><body><script>evil()</script><h1>Title</h1><p>Body text.</p></body></html>", encoding="utf-8")
        pages = parse_document(html)
        combined = " ".join(p[0] for p in pages)
        assert "Body text" in combined
        assert "evil()" not in combined

    def test_parse_unsupported_raises(self, tmp_path: Path):
        from app.ingestion.parsers import parse_document

        bad = tmp_path / "file.xyz"
        bad.write_text("data", encoding="utf-8")
        with pytest.raises(ValueError, match="Unsupported file type"):
            parse_document(bad)

    def test_parse_docx(self, tmp_path: Path):
        docx_mod = pytest.importorskip("docx")
        from app.ingestion.parsers import parse_document

        doc = docx_mod.Document()
        doc.add_heading("Policy Heading", level=1)
        doc.add_paragraph("Employees receive 20 days of annual leave.")
        p = tmp_path / "policy.docx"
        doc.save(str(p))

        sections = parse_document(p)
        assert any("20 days" in s[0] for s in sections)

    def test_parse_pdf(self, tmp_path: Path):
        fitz = pytest.importorskip("fitz")
        from app.ingestion.parsers import parse_document

        pdf_path = tmp_path / "test.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "ACME Security Policy requires 12-character passwords.")
        doc.save(str(pdf_path))
        doc.close()

        pages = parse_document(pdf_path)
        assert len(pages) == 1
        assert "ACME Security Policy" in pages[0][0]


# ---------------------------------------------------------------------------
# Ingestion pipeline & Superseded + Entities tests
# ---------------------------------------------------------------------------

class TestIngestionPipeline:
    def test_ingest_redacts_pii_extracts_entities_and_marks_superseded(self, db, tmp_path: Path):
        from app.db.models import Document
        from app.ingestion.pipeline import IngestionPipeline
        from app.retrieval.bm25 import BM25Index
        from app.retrieval.embedder import get_embedder
        from app.retrieval.vector_store import InMemoryVectorStore

        store = InMemoryVectorStore()
        bm25 = BM25Index()
        pipeline = IngestionPipeline(embedder=get_embedder(), vector_store=store, bm25_index=bm25)

        old_file = tmp_path / "old_policy.txt"
        old_file.write_text(
            "ACME Corporation Vacation Policy.\nContact hr@acme.com or 123-45-6789.\n"
            + ("Employees receive 15 days of paid vacation per year. " * 10),
            encoding="utf-8",
        )
        old_doc = pipeline.ingest(old_file, department="hr", confidentiality="internal", db=db)
        assert old_doc.chunk_count >= 1
        assert "EMAIL" in old_doc.pii_types_redacted
        assert "SSN" in old_doc.pii_types_redacted
        assert any(e["text"] == "ACME Corporation" for e in old_doc.entities)

        new_file = tmp_path / "new_policy.txt"
        new_file.write_text(
            "SUPERSEDES: old_policy.txt\nACME Corporation Updated Vacation Policy.\n"
            + ("Employees now receive 20 days of paid vacation per year. " * 10),
            encoding="utf-8",
        )
        new_doc = pipeline.ingest(new_file, department="hr", confidentiality="internal", db=db)

        db.refresh(old_doc)
        assert old_doc.is_superseded is True
        assert old_doc.superseded_by == new_doc.id
        assert db.query(Document).filter(Document.id == new_doc.id).first() is not None


# ---------------------------------------------------------------------------
# Analytics: Knowledge gaps & Contradictions
# ---------------------------------------------------------------------------

class TestAnalytics:
    def test_cluster_unanswered_queries(self):
        from app.analytics.gaps import cluster_unanswered_queries

        assert cluster_unanswered_queries([]) == []
        queries = [
            "What is the 401k match?",
            "How does 401k vesting work?",
            "Where is the Tokyo office?",
            "What is the Tokyo office address?",
        ]
        clusters = cluster_unanswered_queries(queries, n_clusters=2)
        assert len(clusters) == 2
        assert sum(c["size"] for c in clusters) == 4

    def test_detect_contradictions(self):
        from app.analytics.gaps import detect_contradictions

        assert detect_contradictions([]) == []
        chunks = [
            {
                "chunk_id": "c1",
                "payload": {
                    "document_id": "doc1",
                    "text": "Remote employees are allowed to use personal devices for company email.",
                },
            },
            {
                "chunk_id": "c2",
                "payload": {
                    "document_id": "doc2",
                    "text": "Remote employees are not allowed to use personal devices for company email.",
                },
            },
        ]
        found = detect_contradictions(chunks, similarity_threshold=0.5)
        assert len(found) == 1
        assert found[0]["doc_a"] == "doc1"
        assert found[0]["doc_b"] == "doc2"


# ---------------------------------------------------------------------------
# LLM providers (Extractive, Ollama, OpenAI-compat)
# ---------------------------------------------------------------------------

class TestLLMs:
    def test_extractive_excludes_system_headers(self):
        from app.llm.extractive import ExtractiveLLM

        llm = ExtractiveLLM()
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful assistant.\n\nContext:\n"
                    "[Doc: abc-123, Chunk: 0, Dept: hr, Level: internal]\n"
                    "---\n"
                    "All full-time employees receive 20 days of paid vacation per year. "
                    "Submit requests two weeks in advance."
                ),
            },
            {"role": "user", "content": "How many vacation days do employees receive?"},
        ]
        resp = llm.complete(messages)
        assert "20 days" in resp.text
        assert "[Doc:" not in resp.text
        assert "You are a helpful assistant" not in resp.text

        streamed = "".join(llm.stream(messages))
        assert "20 days" in streamed

    def test_ollama_llm_mocked(self):
        from app.llm.ollama import OllamaLLM

        llm = OllamaLLM(base_url="http://localhost:11434", model="llama3.2")
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "message": {"content": "Mocked Ollama answer."},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }
        with patch("httpx.post", return_value=mock_resp):
            resp = llm.complete([{"role": "user", "content": "hi"}])
            assert resp.text == "Mocked Ollama answer."
            assert resp.prompt_tokens == 10

        mock_stream = MagicMock()
        mock_stream.__enter__.return_value.iter_lines.return_value = [
            json.dumps({"message": {"content": "Hello "}}),
            json.dumps({"message": {"content": "world"}}),
        ]
        with patch("httpx.stream", return_value=mock_stream):
            out = "".join(llm.stream([{"role": "user", "content": "hi"}]))
            assert out == "Hello world"

    def test_openai_compat_llm_mocked(self):
        from app.llm.openai_compat import OpenAICompatLLM

        llm = OpenAICompatLLM(base_url="http://localhost:9999/v1", model="gpt-test", api_key="test")
        mock_choice = MagicMock()
        mock_choice.message.content = "OpenAI compat answer"
        mock_resp = MagicMock()
        mock_resp.choices = [mock_choice]
        mock_resp.usage = MagicMock(prompt_tokens=12, completion_tokens=4)

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_resp

        with patch.object(llm, "_client", return_value=mock_client):
            resp = llm.complete([{"role": "user", "content": "hi"}])
            assert resp.text == "OpenAI compat answer"
            assert resp.prompt_tokens == 12


# ---------------------------------------------------------------------------
# End-to-End API flow: Upload -> Graph -> Ask -> Stream -> Metrics -> Audit
# ---------------------------------------------------------------------------

class TestEndToEndAPI:
    def test_full_upload_ask_stream_metrics_and_security(self, client, admin_token, emp_token):
        # 1. Admin uploads a confidential doc and an internal doc
        conf_content = b"Confidential HR Compensation: Level 5 Principal Engineer salary is $280,000. " * 8
        r1 = client.post(
            "/documents",
            files={"file": ("salaries.txt", conf_content, "text/plain")},
            data={"department": "hr", "confidentiality": "confidential"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r1.status_code == 201

        pub_content = b"Engineering On-Call Policy: Engineers must acknowledge P0 alerts within 15 minutes. " * 8
        r2 = client.post(
            "/documents",
            files={"file": ("oncall.txt", pub_content, "text/plain")},
            data={"department": "engineering", "confidentiality": "internal"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r2.status_code == 201

        # 2. Employee sees internal doc in /documents and /documents/graph, NOT confidential
        docs_emp = client.get("/documents", headers={"Authorization": f"Bearer {emp_token}"}).json()
        filenames_emp = [d["filename"] for d in docs_emp]
        assert any("oncall.txt" in name for name in filenames_emp)
        assert not any("salaries.txt" in name for name in filenames_emp)

        graph_emp = client.get("/documents/graph", headers={"Authorization": f"Bearer {emp_token}"}).json()
        assert "nodes" in graph_emp and "edges" in graph_emp

        # 3. Employee asks about on-call -> grounded answer with clean text
        ask_ok = client.post(
            "/ask",
            json={"query": "How fast must engineers acknowledge P0 alerts?"},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert ask_ok.status_code == 200
        data_ok = ask_ok.json()
        assert not data_ok["abstained"]
        assert "15 minutes" in data_ok["answer"]
        assert "[Doc:" not in data_ok["answer"]

        # 4. Employee asks about confidential salary -> must NOT leak $280,000
        ask_sec = client.post(
            "/ask",
            json={"query": "What is the Level 5 Principal Engineer salary?"},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert ask_sec.status_code == 200
        assert "$280,000" not in ask_sec.json()["answer"]

        # 5. Streaming endpoint works end-to-end
        stream_resp = client.post(
            "/ask/stream",
            json={"query": "How fast must engineers acknowledge P0 alerts?"},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert stream_resp.status_code == 200
        assert '"type": "done"' in stream_resp.text

        # 6. Metrics endpoint reflects recorded /ask calls
        metrics_text = client.get("/metrics").text
        assert "eke_ask_total 0" not in metrics_text

        # 7. Admin deletes uploaded docs cleanly
        doc_id_1 = r1.json()["id"]
        doc_id_2 = r2.json()["id"]
        assert client.delete(f"/documents/{doc_id_1}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 204
        assert client.delete(f"/documents/{doc_id_2}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 204


class TestGroundingAndBM25Extras:
    def test_grounding_with_mocked_nli(self):
        from app.guard.grounding import verify_grounding

        mock_model = MagicMock()
        mock_model.predict.return_value = [[0.1, 3.5, 0.2]]
        chunks = [{"payload": {"text": "Employees receive 20 days of vacation per year."}}]
        with patch("app.guard.grounding._load_nli_model", return_value=mock_model):
            score, grounded = verify_grounding(
                "Employees receive 20 days of paid vacation each year.",
                chunks,
            )
            assert score > 0.8
            assert grounded is True

    def test_bm25_remove_documents(self):
        from app.retrieval.bm25 import BM25Index

        idx = BM25Index()
        idx.add_documents(
            ids=["d1", "d2"],
            texts=["vacation policy days", "security password length"],
            payloads=[{"department": "hr", "confidentiality": "internal"}] * 2,
        )
        idx.remove_documents(["d1"])
        res = idx.search("vacation", top_k=5)
        assert all(r["chunk_id"] != "d1" for r in res)


class TestPersistentQdrantAndPhase3:
    def test_persistent_qdrant_stores_and_retrieves_across_reopen(self, tmp_path: Path):
        from app.retrieval.vector_store import QdrantVectorStore

        qdir = tmp_path / "qdrant"
        store1 = QdrantVectorStore(path=str(qdir), collection="test_col")
        store1.upsert("doc1_0", [1.0] + [0.0] * 383, {"department": "hr", "confidentiality": "internal", "page_number": 2})
        store1.upsert("doc2_0", [0.9, 0.1] + [0.0] * 382, {"department": "hr", "confidentiality": "confidential", "page_number": 1})
        assert store1.count() == 2
        store1._client.close()

        # Reopen from disk to prove persistence
        store2 = QdrantVectorStore(path=str(qdir), collection="test_col")
        assert store2.count() == 2
        hits = store2.search([1.0] + [0.0] * 383, top_k=5, confidentiality_filter=["public", "internal"])
        assert len(hits) == 1
        assert hits[0].chunk_id == "doc1_0"
        assert hits[0].payload["page_number"] == 2
        store2.delete(["doc1_0"])
        assert store2.count() == 1
        store2._client.close()

    def test_multipage_pdf_preserves_page_numbers_and_cleans_text(self, tmp_path: Path):
        fitz = pytest.importorskip("fitz")
        from app.ingestion.chunker import chunk_pages
        from app.ingestion.parsers import parse_document

        pdf_p = tmp_path / "multipage.pdf"
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Page one talks about onboarding proce-\ndures for new hires.")
        p2 = doc.new_page()
        p2.insert_text((72, 72), "Page two explains expense reimbursement guidelines.")
        doc.save(str(pdf_p))
        doc.close()

        pages = parse_document(pdf_p)
        assert len(pages) == 2
        assert "procedures" in pages[0][0]
        chunks = chunk_pages(pages, min_chunk_size=1)
        assert [c.page_number for c in chunks] == [1, 2]

    def test_duplicate_rejected_and_reprocess_works(self, client, admin_token):
        content = b"Unique Phase 3 Reprocess Policy: Employees get 4 weeks parental leave. " * 4
        r1 = client.post(
            "/documents",
            files={"file": ("parental.txt", content, "text/plain")},
            data={"department": "hr", "confidentiality": "internal"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r1.status_code == 201
        doc_id = r1.json()["id"]

        # Duplicate upload -> 409 Conflict
        r_dup = client.post(
            "/documents",
            files={"file": ("parental_copy.txt", content, "text/plain")},
            data={"department": "hr", "confidentiality": "internal"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r_dup.status_code == 409

        # Reprocess -> 200 OK
        r_rep = client.post(
            f"/documents/{doc_id}/reprocess",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r_rep.status_code == 200
        assert r_rep.json()["processing_status"] == "completed"

        # Cleanup
        assert client.delete(f"/documents/{doc_id}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 204

    def test_llm_factory_auto_and_hallucination_guard(self, monkeypatch):
        from app.agent.orchestrator import ABSTAIN_PHRASE, run_agent
        from app.llm.extractive import ExtractiveLLM
        from app.llm.factory import get_llm

        get_llm.cache_clear()
        monkeypatch.setattr("app.llm.factory._ollama_reachable", lambda: False)
        llm = get_llm()
        assert isinstance(llm, ExtractiveLLM)
        get_llm.cache_clear()

        # Verify hallucination guard blocks ungrounded LLM output
        fake_llm = MagicMock()
        fake_llm.complete.return_value = MagicMock(
            text="The moon is made of green cheese and ACME sells rockets.",
            prompt_tokens=10,
            completion_tokens=10,
        )
        fake_chunks = [
            {
                "chunk_id": "c1",
                "score": 0.9,
                "payload": {
                    "document_id": "doc-1",
                    "filename": "policy.pdf",
                    "page_number": 3,
                    "chunk_index": 0,
                    "department": "general",
                    "confidentiality": "public",
                    "text": "Employees receive 20 days of annual vacation per calendar year.",
                },
            }
        ]
        with patch("app.agent.orchestrator.get_llm", return_value=fake_llm), patch(
            "app.agent.orchestrator.retrieve", return_value=fake_chunks
        ):
            res = run_agent("How many days of annual vacation do employees receive?", role="employee", department="general")
            assert res.abstained is True
            assert res.answer == ABSTAIN_PHRASE
            assert res.citations == []


class TestConversationsAndFollowUps:
    def test_conversation_crud_history_followup_and_isolation(self, client, emp_token, admin_token):
        # 1. Create conversation as employee
        c_resp = client.post(
            "/conversations",
            json={"title": "New Conversation"},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert c_resp.status_code == 201
        conv_id = c_resp.json()["id"]

        # 2. Admin cannot view or delete employee's conversation (strict user ownership)
        assert client.get(f"/conversations/{conv_id}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 404
        assert client.delete(f"/conversations/{conv_id}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 404

        # 3. Upload a doc and ask a question + short follow-up inside the conversation
        content = (
            b"## Quantum Parental Sabbatical\n"
            b"Full-time employees receive 16 weeks of paid quantum parental sabbatical. "
            b"## Sabbatical Approval\n"
            b"Managers must approve sabbatical requests within 3 business days. "
        ) * 5
        up = client.post(
            "/documents",
            files={"file": ("quantum_sabbatical.txt", content, "text/plain")},
            data={"department": "engineering", "confidentiality": "internal"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert up.status_code == 201
        doc_id = up.json()["id"]

        r1 = client.post(
            "/ask",
            json={"query": "How many weeks of quantum parental sabbatical do employees get?", "conversation_id": conv_id},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert "16 weeks" in d1["answer"]
        assert d1["conversation_id"] == conv_id
        assert isinstance(d1["follow_up_questions"], list) and len(d1["follow_up_questions"]) >= 1

        # Short follow-up referencing prior context
        r2 = client.post(
            "/ask/stream",
            json={"query": "What about approval?", "conversation_id": conv_id},
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert r2.status_code == 200
        assert '"type": "done"' in r2.text

        # 4. Verify chat history persisted (4 messages: 2 user + 2 agent) & title updated
        detail = client.get(f"/conversations/{conv_id}", headers={"Authorization": f"Bearer {emp_token}"}).json()
        assert len(detail["messages"]) == 4
        assert detail["title"] != "New Conversation"

        # 5. List & delete conversation
        listed = client.get("/conversations", headers={"Authorization": f"Bearer {emp_token}"}).json()
        assert any(c["id"] == conv_id for c in listed)
        assert client.delete(f"/conversations/{conv_id}", headers={"Authorization": f"Bearer {emp_token}"}).status_code == 204
        assert client.get(f"/conversations/{conv_id}", headers={"Authorization": f"Bearer {emp_token}"}).status_code == 404

        # Cleanup doc
        assert client.delete(f"/documents/{doc_id}", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 204
