"""Embeddings via fastembed (ONNX runtime).

Same model as before (all-MiniLM-L6-v2, 384-d, cosine) but ~4x less RAM than
sentence-transformers + torch, so it fits Render's 512 MB free instance.
"""
import logging
from functools import lru_cache

import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_embedding_model():
    from fastembed import TextEmbedding

    name = settings.embedding_model
    if "/" not in name:
        name = f"sentence-transformers/{name}"
    logger.info("Loading embedding model: %s", name)
    return TextEmbedding(model_name=name)


def _normalize(vectors) -> list[list[float]]:
    arr = np.asarray(list(vectors), dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (arr / norms).tolist()


def generate_embedding(text: str) -> list[float]:
    model = get_embedding_model()
    logger.debug("Generating embedding for text length=%d", len(text))
    return _normalize(model.embed([text]))[0]


def generate_embeddings(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """Batch embedding - much faster than one call per chunk."""
    model = get_embedding_model()
    logger.debug("Generating %d embeddings", len(texts))
    return _normalize(model.embed(texts, batch_size=batch_size))
