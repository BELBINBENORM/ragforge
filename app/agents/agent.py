import asyncio
import logging

from google import genai
from google.genai import types

from app.config import settings
from app.mcp.client import get_mcp_client

logger = logging.getLogger(__name__)

# The agent endpoint uses Gemini function calling; without a key it fails at call time only.
client = genai.Client(api_key=settings.gemini_api_key or "unset")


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


async def run_agent(
    question: str,
    session_id: int | None = None,
):
    async with await get_mcp_client() as mcp:

        # Discover MCP tools
        tools_result = await mcp.list_tools()

        function_declarations = []

        for tool in tools_result.tools:
            function_declarations.append(
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or "",
                    parameters=tool.input_schema,
                )
            )

        tools = [
            types.Tool(
                function_declarations=function_declarations
            )
        ]

        if session_id is not None:
            question = (
                f"{question}\n\n"
                f"The current chat session ID is {session_id}. "
                "Use get_conversation_history if previous "
                "messages are relevant."
            )

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part(text=question)
                ],
            )
        ]

        for _ in range(5):

            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    tools=tools,
                ),
            )

            candidate = response.candidates[0]
            contents.append(candidate.content)

            function_calls = [
                part.function_call
                for part in candidate.content.parts
                if part.function_call
            ]

            if not function_calls:

                if response.text:
                    return response.text.strip()

                return "I could not generate an answer."

            tool_results = []

            for function_call in function_calls:

                name = function_call.name
                arguments = dict(function_call.args or {})

                # MCP tool call
                result = await mcp.call_tool(
                    name,
                    arguments,
                )

                tool_results.append(
                    types.Part.from_function_response(
                        name=name,
                        response={
                            "result": result.content
                        },
                    )
                )

            contents.append(
                types.Content(
                    role="user",
                    parts=tool_results,
                )
            )

    raise RuntimeError(
        "Agent exceeded maximum tool-call iterations."
    )