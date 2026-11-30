from pathlib import Path
import sys

# Ensure backend/ modules resolve whether pytest runs from repo root or backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.router import resolve_route
from ingestion import chunk_text


def test_chunk_text_empty_and_whitespace():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_chunk_text_short_single_chunk():
    assert chunk_text("  Annual leave is 25 days.  ", size=100, overlap=20) == [
        "Annual leave is 25 days."
    ]


def test_chunk_text_multi_chunk_overlap_coverage():
    text = "abcdefghij" * 25
    chunks = chunk_text(text, size=100, overlap=20)
    assert len(chunks) == 3
    assert all(len(c) <= 100 for c in chunks)
    reconstructed = chunks[0] + "".join(c[20:] for c in chunks[1:])
    assert reconstructed == text


def test_resolve_route_valid_and_normalized():
    assert resolve_route("rag") == "rag"
    assert resolve_route("  `CREATE_TASK`. ") == "create_task"
    assert resolve_route("'get_datetime'!") == "get_datetime"
    assert resolve_route('"general";') == "general"


def test_resolve_route_unknown_falls_back_to_general():
    assert resolve_route("") == "general"
    assert resolve_route("something else") == "general"
    assert resolve_route("maybe rag") == "general"
