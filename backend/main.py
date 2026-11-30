from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from agent.graph import build_graph
from config import validate_config
import ingestion
from mcp_client import MCPClient
from models import ChatRequest, ChatResponse, DocumentsResponse, UploadResponse
import vectorstore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate configuration and hold the stdio MCP session across app lifetime."""
    # FastAPI lifespan pattern: https://fastapi.tiangolo.com/advanced/events/
    validate_config()
    logger.info("Backend configuration validated")
    mcp_client = MCPClient()
    await mcp_client.start()
    app.state.mcp_client = mcp_client
    app.state.graph = build_graph(mcp_client)
    try:
        yield
    finally:
        await mcp_client.close()


app = FastAPI(title="AI Knowledge Assistant", lifespan=lifespan)

# Open CORS for local Expo development; wildcard origins require allow_credentials=False.
# Source: https://fastapi.tiangolo.com/tutorial/cors/
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)) -> UploadResponse:
    """Ingest a PDF or TXT upload into the persistent ChromaDB store."""
    filename = file.filename or ""
    content = await file.read()
    try:
        document, chunks = await run_in_threadpool(
            ingestion.ingest_document, filename, content
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Document ingestion failed for %s", filename)
        raise HTTPException(
            status_code=500,
            detail="Failed to ingest document.",
        ) from exc
    return UploadResponse(document=document, chunks=chunks)


@app.get("/documents", response_model=DocumentsResponse)
async def list_documents() -> DocumentsResponse:
    """Return distinct source document names stored in ChromaDB."""
    try:
        documents = await run_in_threadpool(vectorstore.list_sources)
    except Exception as exc:
        logger.exception("Failed to list stored documents")
        raise HTTPException(
            status_code=500,
            detail="Failed to list documents.",
        ) from exc
    return DocumentsResponse(documents=documents)


@app.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, req: Request) -> ChatResponse:
    """Route and answer a user chat query via the LangGraph agent."""
    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query must not be empty.")

    try:
        result = await req.app.state.graph.ainvoke(
            {
                "query": query,
                "route": "general",
                "answer": "",
                "sources": [],
                "tool_result": None,
            }
        )
    except Exception as exc:
        logger.exception("Chat processing failed")
        raise HTTPException(
            status_code=500,
            detail="Failed to process chat request.",
        ) from exc

    return ChatResponse(
        answer=result["answer"],
        route=result["route"],
        sources=result.get("sources") or [],
        tool_result=result.get("tool_result"),
    )
