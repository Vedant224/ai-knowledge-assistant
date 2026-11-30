import logging
from typing import Any

import gemini

logger = logging.getLogger(__name__)

VALID_ROUTES = frozenset({"rag", "create_task", "get_datetime", "general"})
_STRIP_CHARS = " \t\r\n`'\".,:;!?*_()[]{}"

ROUTER_PROMPT = """Classify the user query into exactly one of these four routes:
- rag: questions about uploaded documents, policies, notes, or files.
- create_task: requests to create, add, schedule, or remember a task or to-do.
- get_datetime: questions asking for the current date, time, or day.
- general: general knowledge questions, greetings, or anything else.

Reply with ONLY one bare word: rag, create_task, get_datetime, or general.

Query: {query}"""


def resolve_route(raw: str) -> str:
    """Normalize raw router output and fall back to 'general' for unknown values."""
    cleaned = (raw or "").strip().strip(_STRIP_CHARS).strip().lower()
    if cleaned in VALID_ROUTES:
        return cleaned
    return "general"


def router_node(state: dict[str, Any]) -> dict[str, Any]:
    """Classify the incoming query into one valid agent route using Gemini."""
    raw = gemini.generate(ROUTER_PROMPT.format(query=state["query"]))
    route = resolve_route(raw)
    logger.info("Routed query to %s (raw=%r)", route, raw)
    return {"route": route}
