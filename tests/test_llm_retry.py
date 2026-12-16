"""LLM retry / fallback behaviour against Groq's OpenAI-compatible API (HTTP mocked, no network)."""
import pytest

from app.services import llm_service


class Resp:
    def __init__(self, code=200, content="ok", usage=None):
        self.status_code = code
        self.text = "error body" if code != 200 else ""
        self._content = content
        self._usage = usage if usage is not None else {}

    def json(self):
        return {
            "choices": [{"message": {"content": self._content}}],
            "usage": self._usage,
        }


def _patch(monkeypatch, codes, fallback=""):
    """Each HTTP call returns the next status code in `codes` (last one repeats)."""
    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append(json["model"])
        code = codes[min(len(calls) - 1, len(codes) - 1)]
        return Resp(code)

    monkeypatch.setattr(llm_service.httpx, "post", fake_post)
    monkeypatch.setattr(llm_service.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm_service.settings, "groq_api_key", "k")
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", fallback)
    monkeypatch.setattr(llm_service.settings, "llm_max_retries", 3)
    return calls


def test_retries_then_succeeds(monkeypatch):
    calls = _patch(monkeypatch, [503, 503, 200])
    answer, _ = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "ok" and len(calls) == 3


def test_uses_fallback_model_after_repeated_503(monkeypatch):
    calls = _patch(monkeypatch, [503, 503, 503, 200], fallback="backup-model")
    llm_service.generate_answer_with_usage("q", "ctx")
    assert calls[-1] == "backup-model"


def test_non_transient_error_is_not_retried(monkeypatch):
    calls = _patch(monkeypatch, [401])
    with pytest.raises(llm_service.LLMHTTPError):
        llm_service.generate_answer_with_usage("q", "ctx")
    assert len(calls) == 1


def test_quota_error_goes_straight_to_fallback(monkeypatch):
    calls = _patch(monkeypatch, [429, 200], fallback="backup-model")
    llm_service.generate_answer_with_usage("q", "ctx")
    assert calls == [llm_service.settings.groq_model, "backup-model"]


def test_quota_error_without_fallback_waits_once_then_raises(monkeypatch):
    calls = _patch(monkeypatch, [429])
    with pytest.raises(llm_service.LLMHTTPError):
        llm_service.generate_answer_with_usage("q", "ctx")
    assert len(calls) == 2


def test_groq_provider_parses_response_and_usage(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "groq_api_key", "k")
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", "")
    seen = {}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, json=json, auth=headers["Authorization"])
        return Resp(200, " 30 minutes. ", {"prompt_tokens": 50, "completion_tokens": 5})

    monkeypatch.setattr(llm_service.httpx, "post", fake_post)
    answer, usage = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "30 minutes."
    assert usage == {"prompt_tokens": 50, "completion_tokens": 5}
    assert seen["url"].endswith("/openai/v1/chat/completions")
    assert seen["json"]["model"] == "openai/gpt-oss-120b"
    assert seen["json"]["messages"][0]["role"] == "system"
    assert seen["auth"] == "Bearer k"


def test_groq_429_uses_fallback(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(llm_service.time, "sleep", lambda s: None)
    models = []

    def fake_post(url, headers, json, timeout):
        models.append(json["model"])
        return Resp(429 if len(models) == 1 else 200)

    monkeypatch.setattr(llm_service.httpx, "post", fake_post)
    answer, _ = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "ok" and models == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_empty_completion_becomes_refusal(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", "")
    monkeypatch.setattr(llm_service.httpx, "post", lambda url, headers, json, timeout: Resp(200, ""))
    answer, _ = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == llm_service.NO_ANSWER_TEXT
