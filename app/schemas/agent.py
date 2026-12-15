from pydantic import BaseModel, Field


class AgentRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: int | None = None


class AgentResponse(BaseModel):
    answer: str