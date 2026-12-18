"""Agent-level tests: multi-hop, abstention, reformulation."""
from __future__ import annotations


class TestAgent:
    def test_abstain_on_no_context(self):
        """Agent must abstain when vector store is empty."""
        from app.agent.orchestrator import ABSTAIN_PHRASE, run_agent

        result = run_agent(
            query="What planet orbits the sun?",
            role="employee",
            department="general",
        )
        # With no documents, should abstain
        assert result.abstained or ABSTAIN_PHRASE.lower() in result.answer.lower()

    def test_intent_detection(self):
        from app.agent.orchestrator import _detect_intent

        assert _detect_intent("Compare the old and new vacation policy") == "comparison"
        assert _detect_intent("Summarize the security policy") == "summarization"
        assert _detect_intent("What is the password policy?") == "policy_lookup"
        assert _detect_intent("List all employees") == "table_lookup"

    def test_coverage_check(self):
        from app.agent.orchestrator import _check_coverage

        query = "vacation policy employees days"
        chunks = [
            {"payload": {"text": "Employees are entitled to 15 vacation days per year per company policy"}},
        ]
        score = _check_coverage(query, chunks)
        assert score > 0.3

        empty_score = _check_coverage(query, [])
        assert empty_score == 0.0

    def test_query_decomposition_extractive(self):
        """Decomposition with extractive LLM should not crash."""
        from app.agent.orchestrator import _decompose_query
        from app.llm.extractive import ExtractiveLLM

        llm = ExtractiveLLM()
        sub_qs = _decompose_query("What is the vacation policy and expense policy?", llm)
        assert len(sub_qs) >= 1

    def test_trace_contains_steps(self):
        from app.agent.orchestrator import run_agent

        result = run_agent("What is 2+2?", role="employee", department="general")
        step_names = [t.step for t in result.trace]
        assert "sanitize" in step_names
        assert "intent" in step_names
        assert "retrieve" in step_names
