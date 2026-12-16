"""Agent loop with Groq function calling: LLM and MCP are faked (no network, no DB)."""
import asyncio
import json
from types import SimpleNamespace

from app.agents import agent as agent_module


class FakeMCP:
    def __init__(self):
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def list_tools(self):
        tool = SimpleNamespace(
            name="search_documents",
            description="search",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
        )
        return SimpleNamespace(tools=[tool])

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return SimpleNamespace(content=[SimpleNamespace(text="Reset links last 30 minutes.")])


def test_agent_executes_tool_call_then_answers(monkeypatch):
    mcp = FakeMCP()

    async def fake_client():
        return mcp

    bodies = []
    replies = [
        {"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "call_1", "type": "function",
             "function": {"name": "search_documents", "arguments": json.dumps({"query": "reset link"})}}
        ]}}]},
        {"choices": [{"message": {"content": "30 minutes."}}]},
    ]

    def fake_post(body, timeout=60):
        bodies.append(json.loads(json.dumps(body)))
        return replies[len(bodies) - 1]

    monkeypatch.setattr(agent_module, "get_mcp_client", fake_client)
    monkeypatch.setattr(agent_module, "post_chat_completion", fake_post)

    answer = asyncio.run(agent_module.run_agent("How long is the reset link valid?"))

    assert answer == "30 minutes."
    assert mcp.calls == [("search_documents", {"query": "reset link"})]
    assert bodies[0]["tools"][0]["function"]["name"] == "search_documents"
    tool_msg = bodies[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "call_1"
    assert "30 minutes" in tool_msg["content"]
