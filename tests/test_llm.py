import json

from src import llm


def test_call_llm_returns_none_when_unconfigured(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION", llm.ROW_SYSTEM_PROMPT) is None


def test_call_llm_soft_fails_and_logs_on_request_error(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_ISSUE_NARRATION", "test-model")
    monkeypatch.setattr(llm, "TRANSCRIPTS", tmp_path)

    def boom(*a, **k):
        raise ConnectionError("no network")
    monkeypatch.setattr(llm.requests, "post", boom)

    assert llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION", llm.ROW_SYSTEM_PROMPT) is None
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
            return {"choices": [{"message": {"content": json.dumps({"tb:1700": "a sentence"})}}]}

    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: FakeResponse())
    result = llm.call_llm("hello", "LLM_MODEL_ISSUE_NARRATION", llm.ROW_SYSTEM_PROMPT)
    assert result == {"tb:1700": "a sentence"}


def test_narrate_issues_soft_fails_without_a_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    result = llm.narrate_issues([{"key": "issue:0", "file": "x", "line": 1, "amount": None,
                                   "description": "d", "action": "flagged"}])
    assert result == {}


def test_narrate_rows_soft_fails_without_a_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    result = llm.narrate_rows([{"key": "tb:1700", "group_code": "1700", "account_name": "Goodwill",
                                 "amount_gbp": 0, "lineage": [], "linked_issues": []}])
    assert result == {}


def test_narrate_rows_uses_the_row_system_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_ISSUE_NARRATION", "test-model")
    monkeypatch.setattr(llm, "TRANSCRIPTS", tmp_path)

    sent_prompts = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps({"tb:1700": "a sentence"})}}]}

    def fake_post(url, headers, json, timeout):
        sent_prompts.append(json["messages"][0]["content"])
        return FakeResponse()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.narrate_rows([{"key": "tb:1700", "group_code": "1700", "account_name": "Goodwill",
                                 "amount_gbp": 0, "lineage": [], "linked_issues": []}])
    assert result == {"tb:1700": "a sentence"}
    assert sent_prompts[0] == llm.ROW_SYSTEM_PROMPT
    assert sent_prompts[0] != llm.ISSUE_SYSTEM_PROMPT


def test_narrate_issues_uses_the_issue_system_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_ISSUE_NARRATION", "test-model")
    monkeypatch.setattr(llm, "TRANSCRIPTS", tmp_path)

    sent_prompts = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps({"issue:0": "a sentence"})}}]}

    def fake_post(url, headers, json, timeout):
        sent_prompts.append(json["messages"][0]["content"])
        return FakeResponse()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    result = llm.narrate_issues([{"key": "issue:0", "file": "x", "line": 1, "amount": None,
                                   "description": "d", "action": "flagged"}])
    assert result == {"issue:0": "a sentence"}
    assert sent_prompts[0] == llm.ISSUE_SYSTEM_PROMPT
