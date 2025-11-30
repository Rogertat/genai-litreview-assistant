# GenAI Literature Review Assistant

A small FastAPI + vanilla JS app that helps you explore biomedical literature with Groq LLM summarization, PubMed-first retrieval, and Tavily fallback. It keeps the chat UI simple while producing structured article cards and bullet answers you can use in slides.

## What it does
- Accepts a conversational query (e.g., “What is known about immune-related adverse events with immune checkpoint inhibitors?”).
- Extracts a stable topic even when you send follow-ups like “focus on management” or “give me 4–5 bullets.”
- Retrieves papers from PubMed first via NCBI E-utilities; if none are found, it falls back to Tavily (PubMed-biased, then general).
- Summarizes each paper and synthesizes a concise, on-topic answer. Placeholders only appear when no sources are available.
- Renders a two-column UI: chat on the left, ranked article cards on the right with relevance and confidence scores.

## Tech stack
- **Backend:** Python 3, FastAPI, uvicorn
- **LLM:** Groq via `langchain-groq` (model: `compound-beta`)
- **Retrieval:** PubMed E-utilities (esearch/esummary) with Tavily fallback
- **Frontend:** Vanilla HTML/CSS/JS (no frameworks)

## Prerequisites
- Python 3.10+ installed locally
- Groq API key
- Tavily API key (used only if PubMed returns no hits)

## Environment variables
Set these before running the server (shell export or `.env` with a loader):
- `GROQ_API_KEY` – required for Groq LLM calls
- `GROQ_MODEL` – defaults to `compound-beta` if not set
- `TAVILY_API_KEY` – optional; used for retrieval fallback
- `TAVILY_SEARCH_URL` – optional; defaults to `https://api.tavily.com/search`

## Install and run locally
```bash
# Install dependencies
pip install -r requirements.txt

# Start the API + frontend
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```
Visit `http://127.0.0.1:8000/` in your browser.

## Project structure
- `backend/main.py` – FastAPI app, routes, models
- `backend/agents.py` – topic extraction, PubMed/Tavily retrieval, summarization/synthesis
- `backend/config.py` – central config with env-var fallbacks
- `frontend/` – static HTML/CSS/JS for the chat and article cards
- `requirements.txt` – Python dependencies
- `render.yaml` – Render deployment spec

## How retrieval works
1. Extract a stable topic from the first substantive user message. Later “focus on…” or “bullet…” instructions do not overwrite the topic.
2. Query PubMed (esearch + esummary) for that topic (or a refined query if you asked for management/treatment).
3. If PubMed is empty, query Tavily with a PubMed bias; then try general Tavily.
4. If all sources fail, return up to three placeholders with clear messaging.

## How summarization works
- Each paper gets a short bullet summary using the Groq model.
- The final answer is a small set of bullets focused on the extracted topic (not the instruction text).
- Prompts are kept concise to avoid repeating the user question verbatim.

## Render deployment
Render is configured via `render.yaml`:
- Installs `requirements.txt`
- Starts with `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
- Seeds dev keys in the spec; rotate them and set your own secrets before production

## Common pitfalls
- If you see placeholders, PubMed and Tavily both returned no results; check your topic wording or API keys.
- If Groq isn’t set, summaries will fall back to deterministic bullets.
- To keep topics stable across follow-ups, avoid sending a brand-new biomedical question mid-thread; start a new chat instead.

## Contributing
- Keep functions small and readable; avoid heavy abstractions.
- Prefer PubMed results; use Tavily only as a fallback.
- When tweaking prompts, ensure bullets remain concise and non-repetitive.

## License
This project is provided as-is for demo and learning purposes. Add your preferred license before publishing.***
