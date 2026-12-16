from fastapi import APIRouter
import httpx
from sqlalchemy import text

from app.config import settings
from app.database.connection import engine


router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get("/")
def health():
    return {
        "status": "ok",
        "service": "RAGForge API",
    }


@router.get("/database")
def database_health():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT 1")
            )
            result.scalar()

        return {
            "status": "ok",
            "database": "connected",
        }

    except Exception as exc:
        return {
            "status": "error",
            "database": str(exc),
        }


@router.get("/llm")
def llm_health():
    """Checks that the Groq (OpenAI-compatible) API is reachable and the model exists."""
    try:
        r = httpx.get(
            settings.groq_base_url.rstrip("/") + "/models",
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            timeout=15,
        )
        r.raise_for_status()
        ids = {m["id"] for m in r.json().get("data", [])}
        return {
            "status": "ok",
            "provider": "Groq (OpenAI-compatible)",
            "model": settings.groq_model,
            "available": settings.groq_model in ids,
        }
    except Exception as exc:
        return {
            "status": "error",
            "provider": "Groq (OpenAI-compatible)",
            "model": settings.groq_model,
            "available": False,
            "llm": str(exc),
        }
