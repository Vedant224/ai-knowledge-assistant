import asyncio
from datetime import datetime
import json
import logging
from typing import Any, Awaitable, Callable

import config
import gemini
from mcp_client import MCPClient
import vectorstore

logger = logging.getLogger(__name__)

NOT_FOUND_TEXT = "not found in documents"

_RAG_PROMPT = """Answer the question using ONLY the document excerpts below.
If the excerpts do not contain enough information to answer the question, reply with exactly:
not found in documents

Excerpts:
{context}

Question: {query}"""

_TASK_EXTRACT_PROMPT = """Extract a task title and optional due date from the user request.
Today's local date is {today} ({weekday}).
Resolve relative dates such as "today", "tomorrow", or weekday names into YYYY-MM-DD format relative to today's date.
If no due date is specified, set "due_date" to null.

Return ONLY valid JSON matching:
{{"title": "<short task title>", "due_date": "<YYYY-MM-DD or null>"}}

User request: {query}"""


def _strip_markdown_fences(raw: str) -> str:
    """Remove surrounding markdown code fences if present."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _parse_task_fields(raw_json: str, fallback_query: str) -> tuple[str, str | None]:
    """Parse extracted task JSON with safe fallbacks for title and due_date."""
    cleaned = _strip_markdown_fences(raw_json)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("Failed to parse task extraction JSON; falling back to query")
        parsed = {}

    if not isinstance(parsed, dict):
        parsed = {}

    raw_title = parsed.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title:
        title = fallback_query.strip()

    raw_due = parsed.get("due_date")
    if raw_due is None:
        due_date = None
    else:
        due_str = str(raw_due).strip()
        due_date = None if not due_str or due_str.lower() in {"null", "none"} else due_str

    return title, due_date


def rag_node(state: dict[str, Any]) -> dict[str, Any]:
    """Retrieve top document chunks from ChromaDB and generate a grounded answer."""
    query = state["query"]
    query_embedding = gemini.embed([query])[0]
    hits = vectorstore.search(query_embedding, k=config.TOP_K)
    if not hits:
        return {"answer": NOT_FOUND_TEXT, "sources": [], "tool_result": None}

    context = "\n\n".join(
        f"[{hit['source']}]\n{hit['text']}" if hit.get("source") else hit["text"]
        for hit in hits
    )
    answer = gemini.generate(_RAG_PROMPT.format(context=context, query=query)).strip()
    if not answer or NOT_FOUND_TEXT in answer.lower():
        return {"answer": NOT_FOUND_TEXT, "sources": [], "tool_result": None}

    sources = list(dict.fromkeys(hit["source"] for hit in hits if hit.get("source")))
    return {"answer": answer, "sources": sources, "tool_result": None}


def general_node(state: dict[str, Any]) -> dict[str, Any]:
    """Answer general questions directly with Gemini."""
    answer = gemini.generate(state["query"]).strip()
    return {"answer": answer, "sources": [], "tool_result": None}


def make_create_task_node(
    mcp_client: MCPClient,
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Build an async create_task node bound to the injected MCPClient."""

    async def create_task_node(state: dict[str, Any]) -> dict[str, Any]:
        query = state["query"]
        now = datetime.now().astimezone()
        prompt = _TASK_EXTRACT_PROMPT.format(
            today=now.date().isoformat(),
            weekday=now.strftime("%A"),
            query=query,
        )
        raw_json = await asyncio.to_thread(
            gemini.generate,
            prompt,
            "application/json",
        )
        title, due_date = _parse_task_fields(raw_json, fallback_query=query)
        tool_data = await mcp_client.call_tool(
            "create_task",
            {"title": title, "due_date": due_date},
        )
        created_id = tool_data.get("id")
        created_title = tool_data.get("title", title)
        created_due = tool_data.get("due_date")
        if created_due:
            answer = f"Created task #{created_id}: {created_title} (due {created_due})."
        else:
            answer = f"Created task #{created_id}: {created_title}."
        return {
            "answer": answer,
            "sources": [],
            "tool_result": {"tool": "create_task", "result": tool_data},
        }

    return create_task_node


def make_get_datetime_node(
    mcp_client: MCPClient,
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Build an async get_datetime node bound to the injected MCPClient."""

    async def get_datetime_node(state: dict[str, Any]) -> dict[str, Any]:
        tool_data = await mcp_client.call_tool("get_current_datetime", {})
        current_dt = tool_data.get("datetime", "")
        return {
            "answer": f"The current local date and time is {current_dt}.",
            "sources": [],
            "tool_result": {"tool": "get_current_datetime", "result": tool_data},
        }

    return get_datetime_node
