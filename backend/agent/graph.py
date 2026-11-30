from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from agent.nodes import (
    general_node,
    make_create_task_node,
    make_get_datetime_node,
    rag_node,
)
from agent.router import router_node
from mcp_client import MCPClient


class AgentState(TypedDict):
    query: str
    route: str
    answer: str
    sources: list[str]
    tool_result: dict[str, Any] | None


def _select_route(state: AgentState) -> str:
    return state["route"]


def build_graph(mcp_client: MCPClient):
    """Build and compile the LangGraph agent wired with the given MCPClient."""
    # Official LangGraph StateGraph pattern: https://langchain-ai.github.io/langgraph/
    builder = StateGraph(AgentState)

    builder.add_node("router", router_node)
    builder.add_node("rag", rag_node)
    builder.add_node("create_task", make_create_task_node(mcp_client))
    builder.add_node("get_datetime", make_get_datetime_node(mcp_client))
    builder.add_node("general", general_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        _select_route,
        {
            "rag": "rag",
            "create_task": "create_task",
            "get_datetime": "get_datetime",
            "general": "general",
        },
    )
    builder.add_edge("rag", END)
    builder.add_edge("create_task", END)
    builder.add_edge("get_datetime", END)
    builder.add_edge("general", END)

    return builder.compile()
