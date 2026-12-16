import pytest

from app.services import llm_service


class Boom(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


class FakeModels:
    def __init__(self, fail_times, calls, code=503):
        self.fail_times, self.calls, self.code = fail_times, calls, code

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if len(self.calls) <= self.fail_times:
            raise Boom(f"{self.code} error", code=self.code)

        class R:
            text = "ok"
            usage_metadata = None

        return R()


def _patch(monkeypatch, fail_times, fallback="", code=503):
    calls = []
    class FakeClient:
        models = FakeModels(fail_times, calls, code)

    monkeypatch.setattr(llm_service.settings, "llm_provider", "gemini")
    monkeypatch.setattr(llm_service, "client", FakeClient())
    monkeypatch.setattr(llm_service.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm_service.settings, "gemini_fallback_model", fallback)
    monkeypatch.setattr(llm_service.settings, "llm_max_retries", 3)
    return calls


def test_retries_then_succeeds(monkeypatch):
    calls = _patch(monkeypatch, fail_times=2)
    answer, _ = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "ok" and len(calls) == 3


def test_uses_fallback_model(monkeypatch):
    calls = _patch(monkeypatch, fail_times=3, fallback="backup-model")
    llm_service.generate_answer_with_usage("q", "ctx")
    assert calls[-1] == "backup-model"


def test_non_transient_error_is_not_retried(monkeypatch):
    calls = _patch(monkeypatch, fail_times=0)

    def bad(model, contents, config):
        calls.append(model)
        raise Boom("400 invalid api key", code=400)

    monkeypatch.setattr(llm_service.client.models, "generate_content", bad)
    with pytest.raises(Boom):
        llm_service.generate_answer_with_usage("q", "ctx")
    assert len(calls) == 1


def test_quota_error_goes_straight_to_fallback(monkeypatch):
    calls = _patch(monkeypatch, fail_times=1, fallback="backup-model", code=429)
    llm_service.generate_answer_with_usage("q", "ctx")
    assert calls == [llm_service.settings.gemini_model, "backup-model"]


def test_quota_error_without_fallback_waits_once_then_raises(monkeypatch):
    calls = _patch(monkeypatch, fail_times=99, code=429)
    with pytest.raises(Boom):
        llm_service.generate_answer_with_usage("q", "ctx")
    assert len(calls) == 2


def test_groq_provider_parses_response_and_usage(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "llm_provider", "groq")
    monkeypatch.setattr(llm_service.settings, "groq_api_key", "k")
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", "")
    seen = {}

    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return {
                "choices": [{"message": {"content": " 30 minutes. "}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 5},
            }

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, json=json, auth=headers["Authorization"])
        return Resp()

    monkeypatch.setattr(llm_service.httpx, "post", fake_post)
    answer, usage = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "30 minutes."
    assert usage == {"prompt_tokens": 50, "completion_tokens": 5}
    assert seen["json"]["model"] == "openai/gpt-oss-120b"
    assert seen["json"]["messages"][0]["role"] == "system"
    assert seen["auth"] == "Bearer k"


def test_groq_429_uses_fallback(monkeypatch):
    monkeypatch.setattr(llm_service.settings, "llm_provider", "groq")
    monkeypatch.setattr(llm_service.settings, "groq_fallback_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(llm_service.time, "sleep", lambda s: None)
    models = []

    class Resp:
        def __init__(self, code):
            self.status_code, self.text = code, "rate limited"

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}], "usage": {}}

    def fake_post(url, headers, json, timeout):
        models.append(json["model"])
        return Resp(429 if len(models) == 1 else 200)

    monkeypatch.setattr(llm_service.httpx, "post", fake_post)
    answer, _ = llm_service.generate_answer_with_usage("q", "ctx")
    assert answer == "ok" and models == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
