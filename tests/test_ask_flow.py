"""End-to-end test of /chat/ask, /feedback and /metrics with the DB, retrieval
and LLM replaced by fakes (SQLite, no network)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.models import Base, ChatMessage, ChatSession, QueryLog
from app.database.session import get_db
from app.main import app
from app.routers import chat as chat_router

SOURCE = {
    "id": 1, "document_id": 1, "document_title": "FAQ", "chunk_index": 0,
    "content": "Reset links are valid for 30 minutes.", "distance": 0.2, "similarity": 0.8,
}


@pytest.fixture
def api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[ChatSession.__table__, ChatMessage.__table__, QueryLog.__table__])
    Session = sessionmaker(bind=engine)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(chat_router, "search_similar_chunks", lambda **kw: [SOURCE])
    monkeypatch.setattr(
        chat_router, "generate_answer_with_usage",
        lambda **kw: ("30 minutes.", {"prompt_tokens": 100, "completion_tokens": 10}),
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_ask_logs_and_feedback(api):
    r = api.post("/chat/ask", json={"question": "How long is the reset link valid?"})
    assert r.status_code == 200
    d = r.json()
    assert d["answer"] == "30 minutes."
    assert d["prompt_tokens"] == 100 and d["est_cost_usd"] > 0
    assert d["sources"][0]["document_title"] == "FAQ"

    # follow-up in same session
    r2 = api.post("/chat/ask", json={"question": "and then?", "session_id": d["session_id"]})
    assert r2.status_code == 200

    assert api.post("/feedback", json={"log_id": d["log_id"], "rating": -1}).status_code == 200
    assert api.post("/feedback", json={"log_id": 999, "rating": 1}).status_code == 404

    s = api.get("/metrics/summary").json()
    assert s["total_queries"] == 2
    assert s["thumbs_down"] == 1 and s["satisfaction_rate"] == 0.0
    assert s["prompt_tokens"] == 200
    assert s["followup_rate"] == 0.5
    assert s["flagged_count"] == 1

    assert len(api.get("/metrics/timeseries?days=3").json()) == 4
    assert sum(h["queries"] for h in api.get("/metrics/hourly").json()) == 2
    assert len(api.get("/metrics/recent?flagged_only=true").json()) == 1


def test_no_sources_skips_llm(api, monkeypatch):
    monkeypatch.setattr(chat_router, "search_similar_chunks", lambda **kw: [])

    def boom(**kw):
        raise AssertionError("LLM must not be called without context")

    monkeypatch.setattr(chat_router, "generate_answer_with_usage", boom)
    d = api.post("/chat/ask", json={"question": "unrelated"}).json()
    assert "could not find" in d["answer"]
    assert api.get("/metrics/summary").json()["no_answer_count"] == 1


def test_static_pages(api):
    assert api.get("/chat-ui").status_code == 200
    assert api.get("/dashboard").status_code == 200
