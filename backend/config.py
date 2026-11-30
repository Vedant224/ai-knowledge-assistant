import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent

# Load backend/.env first regardless of caller cwd, then fall back to cwd .env.
load_dotenv(BACKEND_DIR / ".env")
load_dotenv()

GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
GEMINI_CHAT_MODEL = os.getenv("GEMINI_CHAT_MODEL") or "gemini-flash-lite-latest"
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL") or "gemini-embedding-001"

CHROMA_PATH = BACKEND_DIR / "chroma"
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION") or "documents"
SQLITE_PATH = BACKEND_DIR / "tasks.db"

CHUNK_SIZE = int(os.getenv("CHUNK_SIZE") or 1000)
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP") or 150)
TOP_K = int(os.getenv("TOP_K") or 4)


def get_gemini_api_key() -> str:
    """Return the trimmed GEMINI_API_KEY from the environment."""
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def validate_config() -> None:
    """Validate required runtime configuration at app startup."""
    if not get_gemini_api_key():
        raise RuntimeError(
            "GEMINI_API_KEY is required. Set it in backend/.env or environment variables."
        )
