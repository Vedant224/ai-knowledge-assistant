from typing import Any

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    document: str
    chunks: int


class DocumentsResponse(BaseModel):
    documents: list[str]


class ChatRequest(BaseModel):
    query: str


class ToolResult(BaseModel):
    tool: str
    result: dict[str, Any]


class ChatResponse(BaseModel):
    answer: str
    route: str
    sources: list[str] = Field(default_factory=list)
    tool_result: ToolResult | None = None
