import pytest

from app.services import llm_service


class Boom(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


class FakeModels:
    def __init__(self, fail_times, calls):
        self.fail_times, self.calls = fail_times, calls

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if len(self.calls) <= self.fail_times:
            raise Boom("503 UNAVAILABLE high demand", code=503)

        class R:
            text = "ok"
            usage_metadata = None

        return R()


def _patch(monkeypatch, fail_times, fallback=""):
    calls = []
    class FakeClient:
        models = FakeModels(fail_times, calls)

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
