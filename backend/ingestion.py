import io
from pathlib import Path

import pypdf
from pypdf.errors import PdfReadError

import config
import gemini
import vectorstore


def chunk_text(
    text: str,
    size: int = config.CHUNK_SIZE,
    overlap: int = config.CHUNK_OVERLAP,
) -> list[str]:
    """Split stripped text into overlapping fixed-size character chunks."""
    if size <= 0:
        raise ValueError("Chunk size must be positive.")
    if overlap < 0 or overlap >= size:
        raise ValueError("Chunk overlap must be >= 0 and < chunk size.")

    text = text.strip()
    if not text:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start += size - overlap
    return chunks


def extract_text(filename: str, content: bytes) -> str:
    """Extract plain text from an uploaded PDF or UTF-8 TXT payload."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        try:
            reader = pypdf.PdfReader(io.BytesIO(content))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except PdfReadError as exc:
            raise ValueError("Could not read PDF file.") from exc
    if suffix == ".txt":
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("TXT file must be valid UTF-8 text.") from exc
    raise ValueError("Unsupported file type. Only .pdf and .txt files are allowed.")


def ingest_document(filename: str, content: bytes) -> tuple[str, int]:
    """Extract, chunk, embed, and store a PDF or TXT document in ChromaDB."""
    doc_name = Path(filename).name.strip()
    if not doc_name:
        raise ValueError("Uploaded file must have a filename.")

    text = extract_text(doc_name, content)
    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("Uploaded file contains no extractable text.")

    embeddings = gemini.embed(chunks)
    vectorstore.add_chunks(chunks, embeddings, doc_name)
    return doc_name, len(chunks)
