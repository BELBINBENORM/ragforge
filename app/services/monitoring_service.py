"""Query logging, feedback and aggregate metrics for the monitoring dashboard."""

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import QueryLog

logger = logging.getLogger(__name__)

NO_ANSWER_TEXT = "I could not find the answer in the provided documents."


def estimate_cost(prompt_tokens: int | None, completion_tokens: int | None) -> float | None:
    if prompt_tokens is None and completion_tokens is None:
        return None
    return (
        (prompt_tokens or 0) * settings.price_input_per_1m
        + (completion_tokens or 0) * settings.price_output_per_1m
    ) / 1_000_000


def is_no_answer(answer: str) -> bool:
    return "could not find the answer" in answer.lower()


def log_query(
    db: Session,
    *,
    question: str,
    answer: str,
    mode: str = "rag",
    session_id: int | None = None,
    sources: list[dict] | None = None,
    retrieval_ms: float | None = None,
    generation_ms: float | None = None,
    total_ms: float = 0.0,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    error: str | None = None,
) -> QueryLog:
    sources = sources or []
    sims = [s["similarity"] for s in sources]

    row = QueryLog(
        session_id=session_id,
        mode=mode,
        question=question,
        answer=answer,
        retrieved_chunk_ids=",".join(str(s["id"]) for s in sources),
        num_sources=len(sources),
        top_similarity=max(sims) if sims else None,
        avg_similarity=(sum(sims) / len(sims)) if sims else None,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
        total_ms=total_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        est_cost_usd=estimate_cost(prompt_tokens, completion_tokens),
        no_answer=is_no_answer(answer),
        error=error,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def set_feedback(db: Session, log_id: int, rating: int, comment: str | None) -> QueryLog | None:
    row = db.get(QueryLog, log_id)
    if row is None:
        return None
    row.feedback = rating
    row.feedback_comment = (comment or "").strip() or None
    db.commit()
    db.refresh(row)
    return row


def _since(days: int) -> datetime:
    return datetime.utcnow() - timedelta(days=days)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    k = min(len(values) - 1, int(round((pct / 100) * (len(values) - 1))))
    return values[k]


def summary(db: Session, days: int = 30) -> dict:
    rows = db.query(QueryLog).filter(QueryLog.created_at >= _since(days)).all()
    n = len(rows)

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else None

    totals = [r.total_ms for r in rows]
    up = sum(1 for r in rows if r.feedback == 1)
    down = sum(1 for r in rows if r.feedback == -1)
    rated = up + down
    sessions = {r.session_id for r in rows if r.session_id is not None}

    flagged = [
        r for r in rows
        if r.no_answer
        or r.error
        or r.feedback == -1
        or (r.top_similarity is not None and r.top_similarity < settings.low_similarity_flag)
    ]

    # Follow-up rate: share of questions that are not the first in their session.
    with_session = [r for r in rows if r.session_id is not None]
    first_ids = {}
    for r in sorted(with_session, key=lambda r: r.created_at):
        first_ids.setdefault(r.session_id, r.id)
    followups = sum(1 for r in with_session if first_ids[r.session_id] != r.id)

    return {
        "window_days": days,
        "total_queries": n,
        "active_sessions": len(sessions),
        "avg_latency_ms": avg(totals),
        "p50_latency_ms": _percentile(totals, 50),
        "p95_latency_ms": _percentile(totals, 95),
        "avg_retrieval_ms": avg([r.retrieval_ms for r in rows]),
        "avg_generation_ms": avg([r.generation_ms for r in rows]),
        "avg_top_similarity": avg([r.top_similarity for r in rows]),
        "prompt_tokens": sum(r.prompt_tokens or 0 for r in rows),
        "completion_tokens": sum(r.completion_tokens or 0 for r in rows),
        "est_cost_usd": sum(r.est_cost_usd or 0 for r in rows),
        "thumbs_up": up,
        "thumbs_down": down,
        "satisfaction_rate": (up / rated) if rated else None,
        "feedback_coverage": (rated / n) if n else None,
        "no_answer_count": sum(1 for r in rows if r.no_answer),
        "error_count": sum(1 for r in rows if r.error),
        "flagged_count": len(flagged),
        "followup_rate": (followups / len(with_session)) if with_session else None,
    }


def timeseries(db: Session, days: int = 14) -> list[dict]:
    """Per-day usage, latency, tokens, cost and feedback."""
    rows = db.query(QueryLog).filter(QueryLog.created_at >= _since(days)).all()
    buckets: dict[str, list[QueryLog]] = {}
    for r in rows:
        buckets.setdefault(r.created_at.strftime("%Y-%m-%d"), []).append(r)

    out = []
    for i in range(days, -1, -1):
        day = (datetime.utcnow() - timedelta(days=i)).strftime("%Y-%m-%d")
        rs = buckets.get(day, [])
        lat = [r.total_ms for r in rs]
        out.append({
            "date": day,
            "queries": len(rs),
            "avg_latency_ms": (sum(lat) / len(lat)) if lat else None,
            "tokens": sum((r.prompt_tokens or 0) + (r.completion_tokens or 0) for r in rs),
            "cost_usd": sum(r.est_cost_usd or 0 for r in rs),
            "thumbs_up": sum(1 for r in rs if r.feedback == 1),
            "thumbs_down": sum(1 for r in rs if r.feedback == -1),
        })
    return out


def hourly_usage(db: Session, days: int = 30) -> list[dict]:
    """Queries by hour of day (UTC) - shows peak usage times."""
    created = (
        db.query(QueryLog.created_at)
        .filter(QueryLog.created_at >= _since(days))
        .all()
    )
    counts: dict[int, int] = {}
    for (ts,) in created:
        counts[ts.hour] = counts.get(ts.hour, 0) + 1
    return [{"hour": h, "queries": counts.get(h, 0)} for h in range(24)]


def recent(db: Session, limit: int = 50, flagged_only: bool = False) -> list[QueryLog]:
    q = db.query(QueryLog).order_by(QueryLog.created_at.desc())
    if flagged_only:
        q = q.filter(
            (QueryLog.no_answer.is_(True))
            | (QueryLog.error.isnot(None))
            | (QueryLog.feedback == -1)
            | (QueryLog.top_similarity < settings.low_similarity_flag)
        )
    return q.limit(limit).all()
