import time

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.config import settings
from app.database.session import get_db

from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageResponse,
    ChatResponse,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionUpdate,
)

from app.services.chat_service import (
    create_chat_session,
    delete_chat_session,
    get_chat_messages,
    get_chat_session,
    get_chat_sessions,
    save_message,
    update_chat_title,
)

from app.services.llm_service import (
    NO_ANSWER_TEXT,
    generate_answer_with_usage,
)

from app.services.monitoring_service import log_query

from app.services.search_service import (
    search_similar_chunks,
)


router = APIRouter(
    prefix="/chat",
    tags=["Chat"],
)


@router.post(
    "/sessions",
    response_model=ChatSessionResponse,
)
def create_session(
    request: ChatSessionCreate,
    db: Session = Depends(get_db),
):

    return create_chat_session(
        db=db,
        title=request.title,
    )


@router.get(
    "/sessions",
    response_model=list[ChatSessionResponse],
)
def list_sessions(
    db: Session = Depends(get_db),
):

    return get_chat_sessions(
        db
    )


@router.get(
    "/sessions/{session_id}",
    response_model=ChatSessionResponse,
)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
):

    session = get_chat_session(
        db=db,
        session_id=session_id,
    )

    if session is None:

        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    return session


@router.patch(
    "/sessions/{session_id}",
    response_model=ChatSessionResponse,
)
def update_session(
    session_id: int,
    request: ChatSessionUpdate,
    db: Session = Depends(get_db),
):

    session = get_chat_session(
        db=db,
        session_id=session_id,
    )

    if session is None:

        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    return update_chat_title(
        db=db,
        session=session,
        title=request.title,
    )


@router.delete(
    "/sessions/{session_id}",
)
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
):

    session = get_chat_session(
        db=db,
        session_id=session_id,
    )

    if session is None:

        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    delete_chat_session(
        db=db,
        session=session,
    )

    return {
        "message": "Chat session deleted.",
        "session_id": session_id,
    }


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[ChatMessageResponse],
)
def get_session_messages(
    session_id: int,
    db: Session = Depends(get_db),
):

    session = get_chat_session(
        db=db,
        session_id=session_id,
    )

    if session is None:

        raise HTTPException(
            status_code=404,
            detail="Chat session not found.",
        )

    return get_chat_messages(
        db=db,
        session_id=session_id,
    )


def _build_context(sources: list[dict]) -> str:
    return "\n\n".join(
        f"[Source {i}: {s['document_title']}, chunk {s['chunk_index']}]\n{s['content']}"
        for i, s in enumerate(sources, start=1)
    )


@router.post(
    "/ask",
    response_model=ChatAskResponse,
)
def ask(
    request: ChatAskRequest,
    db: Session = Depends(get_db),
):
    """Classic RAG: embed -> retrieve top-k -> prompt -> Groq (OpenAI-compatible LLM).

    Every call is logged (latency split, tokens, cost, similarity) so it
    shows up on the monitoring dashboard; use `log_id` to submit feedback.
    """

    started = time.perf_counter()

    if request.session_id is not None:
        session = get_chat_session(db=db, session_id=request.session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Chat session not found.")
    else:
        session = create_chat_session(db=db, title=request.question[:60])

    history = [
        {"role": m.role, "content": m.content}
        for m in get_chat_messages(
            db=db, session_id=session.id, limit=settings.max_chat_history
        )
    ]

    t0 = time.perf_counter()
    sources = search_similar_chunks(
        db=db,
        query=request.question,
        top_k=request.top_k,
        similarity_threshold=request.similarity_threshold,
    )
    retrieval_ms = (time.perf_counter() - t0) * 1000

    usage = {"prompt_tokens": None, "completion_tokens": None}
    generation_ms = 0.0
    error = None

    if not sources:
        # Nothing relevant retrieved: refuse without spending LLM tokens.
        answer = NO_ANSWER_TEXT
    else:
        t1 = time.perf_counter()
        try:
            answer, usage = generate_answer_with_usage(
                question=request.question,
                context=_build_context(sources),
                chat_history=history,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            answer = "The AI service is busy or rate-limited right now. Please try again in a minute."
        generation_ms = (time.perf_counter() - t1) * 1000

    total_ms = (time.perf_counter() - started) * 1000

    log = log_query(
        db,
        question=request.question,
        answer=answer,
        mode="rag",
        session_id=session.id,
        sources=sources,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
        total_ms=total_ms,
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        error=error,
    )

    if error is None:
        save_message(db=db, session_id=session.id, role="user", content=request.question)
        save_message(db=db, session_id=session.id, role="assistant", content=answer)

    if error is not None:
        raise HTTPException(status_code=503, detail=answer)

    return ChatAskResponse(
        log_id=log.id,
        session_id=session.id,
        question=request.question,
        answer=answer,
        sources=sources,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
        total_ms=total_ms,
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        est_cost_usd=log.est_cost_usd,
    )
