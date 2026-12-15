import logging
import time

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.agent import run_agent
from app.database.session import get_db
from app.schemas.agent import AgentRequest, AgentResponse
from app.services.chat_service import save_message
from app.services.monitoring_service import log_query

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/agent",
    tags=["Agent"],
)


@router.post("/run", response_model=AgentResponse)
async def run_agent_endpoint(
    request: AgentRequest,
    db: Session = Depends(get_db),
):
    started = time.perf_counter()
    error = None

    try:
        answer = await run_agent(
            question=request.question,
            session_id=request.session_id,
        )
    except Exception as exc:
        logger.exception("Agent run failed")
        error = f"{type(exc).__name__}: {exc}"
        answer = "The AI service is temporarily unavailable. Please try again in a few minutes."

    total_ms = (time.perf_counter() - started) * 1000

    log_query(
        db,
        question=request.question,
        answer=answer,
        mode="agent",
        session_id=request.session_id,
        total_ms=total_ms,
        error=error,
    )

    if request.session_id is not None and error is None:
        save_message(db=db, session_id=request.session_id, role="user", content=request.question)
        save_message(db=db, session_id=request.session_id, role="assistant", content=answer)

    return AgentResponse(answer=answer)
