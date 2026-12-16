from google import genai
from google.genai import types

from app.config import settings

import logging
import time

logger = logging.getLogger(__name__)

NO_ANSWER_TEXT = "I could not find the answer in the provided documents."


SYSTEM_PROMPT = """
You are an AI assistant for a document-based knowledge and
question-answering system.

Your job is to answer questions using the retrieved document
context provided to you.

Rules:

1. Use the retrieved documents as the primary source of truth.
2. Do not invent facts.
3. Do not make unsupported claims.
4. Use conversation history when resolving references such as
   "he", "she", "it", "that document", or "his skills".
5. If the answer is not supported by the retrieved context,
   say exactly:

"I could not find the answer in the provided documents."

6. Keep answers clear and concise.
"""


def build_prompt(
    question: str,
    context: str,
    chat_history: list[dict],
) -> str:

    history_text = "No previous conversation."

    if chat_history:

        history_parts = []

        for message in chat_history:

            role = message["role"].upper()
            content = message["content"]

            history_parts.append(
                f"{role}: {content}"
            )

        history_text = "\n".join(history_parts)

    return f"""
Previous conversation:

{history_text}

Retrieved document context:

{context}

Current question:

{question}

Answer:
"""

client = genai.Client(
    api_key=settings.gemini_api_key
)


QUOTA_WAIT_S = 15

TRANSIENT_MARKERS = ("503", "429", "500", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded", "high demand", "timed out")


def _is_transient(exc: Exception) -> bool:
    code = getattr(exc, "code", None)
    if code in (429, 500, 503, 504):
        return True
    return any(m.lower() in str(exc).lower() for m in TRANSIENT_MARKERS)


def _is_quota(exc: Exception) -> bool:
    """429 / RESOURCE_EXHAUSTED: our own rate limit - hammering retries makes it worse."""
    if getattr(exc, "code", None) == 429:
        return True
    text = str(exc).lower()
    return "429" in text or "resource_exhausted" in text or "toomanyrequests" in text


def _generate_with_retry(prompt: str):
    """Call Gemini with sensible retry behaviour.

    - 503 / timeouts (capacity): retry the primary model with short backoff.
    - 429 (quota / rate limit): do not hammer. Switch to the fallback model if
      one is configured, otherwise wait once (QUOTA_WAIT_S) and try again.
    - After the primary is exhausted, try the fallback model once.
    """

    fallback = settings.gemini_fallback_model
    model = settings.gemini_model
    capacity_tries = 0
    quota_waited = False
    used_fallback = False

    while True:
        try:
            logger.info("LLM request started model=%s", model)
            return client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
            )
        except Exception as exc:
            if not _is_transient(exc):
                raise

            if fallback and not used_fallback and (
                _is_quota(exc) or capacity_tries + 1 >= max(1, settings.llm_max_retries)
            ):
                logger.warning("LLM %s failed (%s); switching to fallback %s", model, type(exc).__name__, fallback)
                model, used_fallback = fallback, True
                continue

            if _is_quota(exc):
                if quota_waited:
                    raise
                quota_waited = True
                logger.warning("LLM rate-limited; waiting %ss once", QUOTA_WAIT_S)
                time.sleep(QUOTA_WAIT_S)
                continue

            capacity_tries += 1
            if capacity_tries >= max(1, settings.llm_max_retries):
                raise
            delay = min(2 ** capacity_tries, 10)
            logger.warning("LLM capacity error (%s); retrying in %ss", type(exc).__name__, delay)
            time.sleep(delay)


def generate_answer_with_usage(
    question: str,
    context: str,
    chat_history: list[dict] | None = None,
) -> tuple[str, dict]:
    """Returns (answer, usage) where usage has prompt/completion token counts."""

    prompt = build_prompt(
        question=question,
        context=context,
        chat_history=chat_history or [],
    )

    response = _generate_with_retry(prompt)

    meta = getattr(response, "usage_metadata", None)
    usage = {
        "prompt_tokens": getattr(meta, "prompt_token_count", None),
        "completion_tokens": getattr(meta, "candidates_token_count", None),
    }

    answer = (response.text or "").strip() or NO_ANSWER_TEXT
    logger.info("LLM response generated usage=%s", usage)
    return answer, usage


def generate_answer(
    question: str,
    context: str,
    chat_history: list[dict] | None = None,
) -> str:
    answer, _ = generate_answer_with_usage(question, context, chat_history)
    return answer
