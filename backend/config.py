"""Central config values; override via env vars before deploying to production."""

from __future__ import annotations

import os

GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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",
)

TAVILY_API_KEY = os.getenv(
    "TAVILY_API_KEY",
    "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",
)

GROQ_MODEL = os.getenv("GROQ_MODEL", "compound-beta")
