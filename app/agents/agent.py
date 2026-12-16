"""Tool-using agent.

The agent talks to Groq's OpenAI-compatible Chat Completions API with
function calling (default model: ``openai/gpt-oss-120b``). Tools are
discovered at runtime from the MCP server (``app.mcp.server``) and each
tool call requested by the model is executed through the MCP client.
"""

import asyncio
import json
import logging

from app.config import settings
from app.mcp.client import get_mcp_client
from app.services.llm_service import post_chat_completion

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 5


SYSTEM_PROMPT = """
You are an AI assistant for a document-based knowledge
and question-answering system.

ALWAYS call search_documents before answering a factual question.
Use get_conversation_history when the question refers to earlier turns.

Rules:

1. Use retrieved documents as the primary source of truth.
2. Do not invent information.
3. Do not make unsupported claims.
4. Use conversation history when it is relevant.
5. If the retrieved documents do not support an answer, say exactly:
   "I could not find the answer in the provided documents."
6. Keep answers clear and concise.
"""


def _tool_schema(tool) -> dict:
    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
    return schema or {"type": "object", "properties": {}}


def _result_to_text(result) -> str:
    """Flatten an MCP tool result into the string an OpenAI `tool` message needs."""
    parts = []
    for item in getattr(result, "content", None) or []:
        text = getattr(item, "text", None)
        parts.append(text if text is not None else str(item))
    return "\n".join(parts)


async def run_agent(
    question: str,
    session_id: int | None = None,
):
    async with await get_mcp_client() as mcp:

        # Discover MCP tools and expose them as OpenAI-style function tools.
        tools_result = await mcp.list_tools()

        tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": _tool_schema(tool),
                },
            }
            for tool in tools_result.tools
        ]

        if session_id is not None:
            question = (
                f"{question}\n\n"
                f"The current chat session ID is {session_id}. "
                "Use get_conversation_history if previous "
                "messages are relevant."
            )

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]

        for _ in range(MAX_ITERATIONS):

            body = {
                "model": settings.groq_model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
                "temperature": 0.2,
            }
            if settings.groq_reasoning_effort:
                body["reasoning_effort"] = settings.groq_reasoning_effort

            data = await asyncio.to_thread(post_chat_completion, body)

            message = (data.get("choices") or [{}])[0].get("message") or {}
            tool_calls = message.get("tool_calls") or []

            if not tool_calls:
                text = (message.get("content") or "").strip()
                return text or "I could not generate an answer."

            # Echo the assistant turn (with its tool calls) back into the conversation.
            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )

            for call in tool_calls:
                fn = call.get("function") or {}
                name = fn.get("name", "")

                try:
                    arguments = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    arguments = {}

                # MCP tool call
                result = await mcp.call_tool(name, arguments)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id"),
                        "content": _result_to_text(result),
                    }
                )

    raise RuntimeError(
        "Agent exceeded maximum tool-call iterations."
    )
