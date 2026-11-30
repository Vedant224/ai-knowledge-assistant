import os

from google import genai
from google.genai import types

import config

EMBED_BATCH_SIZE = 100

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    """Lazily construct and cache the google-genai client."""
    # google-genai 3.x defaults to v1, while alias models like gemini-flash-latest
    # are served on v1beta unless overridden via GOOGLE_GENAI_API_VERSION.
    # Official docs: https://ai.google.dev/gemini-api/docs
    global _client
    if _client is None:
        api_key = config.get_gemini_api_key() or None
        http_options = (
            None
            if os.getenv("GOOGLE_GENAI_API_VERSION")
            else types.HttpOptions(api_version="v1beta")
        )
        _client = genai.Client(api_key=api_key, http_options=http_options)
    return _client


def embed(texts: list[str]) -> list[list[float]]:
    """Embed texts using Gemini in batches of at most 100."""
    if not texts:
        return []

    client = _get_client()
    vectors: list[list[float]] = []

    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]
        response = client.models.embed_content(
            model=config.GEMINI_EMBED_MODEL,
            contents=batch,
        )
        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise RuntimeError(
                f"Expected {len(batch)} embeddings from Gemini, got {len(embeddings)}."
            )
        for item in embeddings:
            if item.values is None:
                raise RuntimeError("Gemini returned an embedding without vector values.")
            vectors.append(list(item.values))

    return vectors


def generate(prompt: str, response_mime_type: str | None = None) -> str:
    """Generate text from Gemini for a prompt, optionally forcing a MIME type."""
    client = _get_client()
    gen_config = (
        types.GenerateContentConfig(response_mime_type=response_mime_type)
        if response_mime_type
        else None
    )
    response = client.models.generate_content(
        model=config.GEMINI_CHAT_MODEL,
        contents=prompt,
        config=gen_config,
    )
    return response.text or ""
