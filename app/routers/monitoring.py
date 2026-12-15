from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services import monitoring_service as mon

router = APIRouter(tags=["Monitoring"])


class FeedbackRequest(BaseModel):
    log_id: int
    rating: Literal[1, -1] = Field(description="1 = thumbs up, -1 = thumbs down")
    comment: str | None = Field(default=None, max_length=1000)


@router.post("/feedback")
def submit_feedback(request: FeedbackRequest, db: Session = Depends(get_db)):
    row = mon.set_feedback(db, request.log_id, request.rating, request.comment)
    if row is None:
        raise HTTPException(status_code=404, detail="Query log not found.")
    return {"log_id": row.id, "feedback": row.feedback}


@router.get("/metrics/summary")
def metrics_summary(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    return mon.summary(db, days)


@router.get("/metrics/timeseries")
def metrics_timeseries(days: int = Query(14, ge=1, le=90), db: Session = Depends(get_db)):
    return mon.timeseries(db, days)


@router.get("/metrics/hourly")
def metrics_hourly(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    return mon.hourly_usage(db, days)


@router.get("/metrics/recent")
def metrics_recent(
    limit: int = Query(50, ge=1, le=200),
    flagged_only: bool = False,
    db: Session = Depends(get_db),
):
    rows = mon.recent(db, limit, flagged_only)
    return [
        {
            "id": r.id,
            "created_at": r.created_at.isoformat() + "Z",
            "mode": r.mode,
            "question": r.question,
            "answer": r.answer,
            "top_similarity": r.top_similarity,
            "total_ms": r.total_ms,
            "tokens": (r.prompt_tokens or 0) + (r.completion_tokens or 0),
            "feedback": r.feedback,
            "feedback_comment": r.feedback_comment,
            "no_answer": r.no_answer,
            "error": r.error,
        }
        for r in rows
    ]
