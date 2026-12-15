import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.core.logging_config import configure_logging
from app.database.init_db import initialize_database
from app.routers import agent, chat, documents, health, monitoring, search


configure_logging()
logger = logging.getLogger(__name__)


STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Creates pgvector extension, new tables (query_logs) and the HNSW index.
    try:
        initialize_database()
    except Exception:
        logger.exception("Database initialisation failed")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="RAGForge",
    description=(
        "Document ingestion, semantic search, RAG, "
        "ML prediction, and agent tooling."
    ),
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    started = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled request error: %s %s",
            request.method,
            request.url.path,
        )
        raise

    duration_ms = (time.perf_counter() - started) * 1000

    logger.info(
        "%s %s -> %s (%.2f ms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )

    return response


app.include_router(health.router)
app.include_router(documents.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(agent.router)
app.include_router(monitoring.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/chat-ui", include_in_schema=False)
def chat_ui():
    return FileResponse(STATIC_DIR / "chat.html")


@app.get("/dashboard", include_in_schema=False)
def dashboard_ui():
    return FileResponse(STATIC_DIR / "dashboard.html")


@app.get("/")
def root():
    return {
        "message": "RAGForge API is running.",
        "chat": "/chat-ui",
        "dashboard": "/dashboard",
        "docs": "/docs",
        "health": "/health/",
    }