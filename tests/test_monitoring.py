from app.services.monitoring_service import (
    _percentile,
    estimate_cost,
    is_no_answer,
)


def test_percentile():
    assert _percentile([], 95) is None
    assert _percentile([10, 20, 30, 40, 100], 50) == 30
    assert _percentile([10, 20, 30, 40, 100], 95) == 100


def test_cost_estimate():
    assert estimate_cost(None, None) is None
    assert estimate_cost(1_000_000, 0) > 0


def test_no_answer_detection():
    assert is_no_answer("I could not find the answer in the provided documents.")
    assert not is_no_answer("The reset link is valid for 30 minutes.")


def test_feedback_validation(client):
    r = client.post("/feedback", json={"log_id": 1, "rating": 5})
    assert r.status_code == 422


def test_ask_validation(client):
    r = client.post("/chat/ask", json={"question": ""})
    assert r.status_code == 422
