import json

from src import llm


def test_call_llm_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION") is None


def test_call_llm_soft_fails_and_logs_on_request_error(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_ISSUE_NARRATION", "test-model")
    monkeypatch.setattr(llm, "TRANSCRIPTS", tmp_path)

    def boom(*a, **k):
        raise ConnectionError("no network")
    monkeypatch.setattr(llm.requests, "post", boom)

    assert llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION") is None
    logged = list(tmp_path.glob("*.json"))
    assert len(logged) == 1
    assert "call failed" in json.loads(logged[0].read_text())["response"]


def test_call_llm_parses_structured_response(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_ISSUE_NARRATION", "test-model")
    monkeypatch.setattr(llm, "TRANSCRIPTS", tmp_path)

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(
                {"summary": "all clear", "all_issues_covered": True})}}]}

    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: FakeResponse())
    result = llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION")
    assert result == {"summary": "all clear", "all_issues_covered": True}


def test_narrate_issues_soft_fails_without_a_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    result = llm.narrate_issues([{"file": "x", "line": 1, "amount": None, "description": "d"}])
    assert result == {"summary": None, "note": "AI review unavailable for these rows"}
