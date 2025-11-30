"""FastAPI app that ties the agents to a lightweight frontend."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.agents import run_litreview_pipeline

frontend_path = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="GenAI Literature Review Assistant", version="0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if frontend_path.exists():
    app.mount("/assets", StaticFiles(directory=frontend_path), name="assets")


class ChatMessage(BaseModel):
    """Incoming chat lines from the user or assistant."""

    role: str
    content: str


class ChatRequest(BaseModel):
    """Request payload wrapping the chat history."""

    messages: List[ChatMessage]


class Paper(BaseModel):
    """A paper returned by the pipeline."""

    title: str
    year: Optional[int] = None
    source: str
    relevance_score: float
    confidence: float
    url: str
    summary: str


class ChatResponse(BaseModel):
    """Response sent back to the frontend."""

    topic: str
    answer: str
    papers: List[Paper]


@app.get("/", response_class=FileResponse, response_model=None)
def serve_frontend():
    """Serve the SPA homepage file directly to avoid Pydantic response coercion."""
    index_html = frontend_path / "index.html"
    if index_html.exists():
        return FileResponse(index_html)
    raise HTTPException(status_code=404, detail="Frontend not found.")


@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest) -> ChatResponse:
    """Convert the chat request into a literature review answer."""

    try:
        plain_messages = [message.dict() for message in payload.messages]
        result = run_litreview_pipeline(plain_messages)
        return ChatResponse(**result)
    except Exception as exc:  # pragma: no cover
        print(f"Pipeline error: {exc}")
        raise HTTPException(status_code=500, detail="Unable to generate a response right now.")
