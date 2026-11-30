import uuid
from typing import Any

import chromadb
from chromadb.api.models.Collection import Collection

import config

_client: Any = None
_collection: Collection | None = None


def _get_collection() -> Collection:
    """Lazily initialize the persistent ChromaDB collection without a default embedder."""
    # Disable default embedder since Gemini provides all vectors.
    # Source: https://docs.trychroma.com/
    global _client, _collection
    if _collection is None:
        config.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(config.CHROMA_PATH))
        _collection = _client.get_or_create_collection(
            name=config.CHROMA_COLLECTION,
            embedding_function=None,
        )
    return _collection


def add_chunks(chunks: list[str], embeddings: list[list[float]], source: str) -> None:
    """Replace any existing chunks for source and store the new chunks and embeddings."""
    if len(chunks) != len(embeddings):
        raise ValueError("Number of chunks must match number of embeddings.")
    if not chunks:
        return

    collection = _get_collection()
    collection.delete(where={"source": source})
    collection.add(
        ids=[str(uuid.uuid4()) for _ in chunks],
        documents=chunks,
        embeddings=embeddings,
        metadatas=[{"source": source} for _ in chunks],
    )


def search(query_embedding: list[float], k: int = config.TOP_K) -> list[dict[str, str]]:
    """Return top-k matching chunks and source names by vector similarity."""
    if k <= 0:
        return []

    collection = _get_collection()
    count = collection.count()
    if count == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, count),
        include=["documents", "metadatas"],
    )
    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    return [
        {"text": doc, "source": str((meta or {}).get("source", ""))}
        for doc, meta in zip(docs, metas)
    ]


def list_sources() -> list[str]:
    """Return sorted distinct document source names stored in the collection."""
    collection = _get_collection()
    if collection.count() == 0:
        return []

    results = collection.get(include=["metadatas"])
    metadatas = results.get("metadatas") or []
    sources = {
        str(meta["source"])
        for meta in metadatas
        if meta and meta.get("source")
    }
    return sorted(sources)
