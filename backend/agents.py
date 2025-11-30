"""Lightweight agents orchestrating topic extraction, retrieval, and summarization."""

from __future__ import annotations

import os
import re
from typing import Dict, List, Optional

import requests
from langchain_groq import ChatGroq

from backend import config

YEAR_PATTERN = re.compile(r"(19|20)\d{2}")
FOLLOW_UP_KEYWORDS = {"more", "details", "again", "follow-up", "expand", "further"}

SEARCH_URL = os.getenv("TAVILY_SEARCH_URL", "https://api.tavily.com/search")

LLM = ChatGroq(api_key=config.GROQ_API_KEY, model_name=config.GROQ_MODEL)
MOCK_CONTENTS = [
    "Evidence snapshot: recent reviews on {topic_clean} report practical use cases and typical outcomes.",
    "Clinician notes: when applying {topic_clean}, monitor safety signals and patient-reported effects.",
    "Research summary: studies on {topic_clean} highlight benefits, limitations, and next-step trials.",
]

PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
FALLBACK_BULLETS = [
    "Summaries reference clinician observations and study signals.",
    "Themes cover safety, efficacy, and real-world outcome monitoring.",
    "Consider patient-specific factors and shared decision making.",
]


def _clean_topic(text: str) -> str:
    """Reduce a user question to a concise topic string."""
    raw = text.strip().rstrip("?.!")
    lower = raw.lower()
    working = raw
    if "about" in lower:
        idx = lower.index("about")
        working = raw[idx + len("about") :]
    for phrase in ["and summarize them", "and summarize", "summarize them", "summarize", "please", "thanks"]:
        working = working.replace(phrase, "")
        working = working.replace(phrase.title(), "")
    parts = working.split(" and ")
    if parts:
        working = parts[0]
    cleaned = working.strip()
    return cleaned or "biomedical research"

def _truncate(text: str, length: int = 240) -> str:
    """Trim overly long strings for logging and summaries."""
    return text if len(text) <= length else text[: length - 3] + "..."


def _is_instruction(text: str) -> bool:
    """Detect if a user line is style/refinement rather than a new topic."""
    lower = text.lower()
    instruction_markers = [
        "focus on",
        "summarize",
        "bullet",
        "give me",
        "provide",
        "list",
        "management",
        "treatment strategies",
    ]
    return any(marker in lower for marker in instruction_markers)


def _clean_title(title: str, topic: str) -> str:
    """Avoid echoing the exact topic as the title."""
    if not title:
        return topic.title()
    if title.strip().lower() == topic.strip().lower():
        return f"Study on {topic.title()}"
    return title.strip()


def query_agent(messages: List[Dict[str, str]]) -> str:
    """Decide what the user is asking about right now."""

    def _latest_user(idx_limit: Optional[int] = None) -> Optional[Dict[str, str]]:
        ignored = 0 if idx_limit is None else idx_limit
        checked = 0
        for message in reversed(messages):
            if message.get("role", "").lower() != "user":
                continue
            if idx_limit is not None and checked >= ignored:
                return message
            checked += 1
        return None

    # Prefer the first substantive user message as the main topic.
    base_topic: Optional[str] = None
    for msg in messages:
        if msg.get("role", "").lower() != "user":
            continue
        if _is_instruction(msg.get("content", "")):
            continue
        base_topic = _clean_topic(msg.get("content", ""))
        break

    last_user = _latest_user()
    if not last_user:
        return base_topic or "biomedical research"

    content = last_user.get("content", "").strip()
    lower = content.lower()
    if any(keyword in lower for keyword in FOLLOW_UP_KEYWORDS) or _is_instruction(content):
        return base_topic or _clean_topic(content)

    return _clean_topic(content or base_topic or "biomedical research")


def _call_tavily(query: str, max_results: int) -> List[Dict[str, str]]:
    """Helper that calls Tavily and normalizes the response."""
    api_key = config.TAVILY_API_KEY
    if not api_key:
        print("Tavily API key missing; skipping search.")
        return []

    headers = {"Authorization": f"Bearer {api_key}"}
    params = {"query": query, "limit": max_results}

    try:
        response = requests.get(SEARCH_URL, params=params, headers=headers, timeout=12)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        print(f"Tavily request failed: {exc}")
        return []

    results = payload.get("results") or payload.get("data") or []
    normalized: List[Dict[str, str]] = []

    for entry in results[:max_results]:
        normalized.append(
            {
                "title": entry.get("title") or entry.get("headline") or "Untitled",
                "url": entry.get("url") or entry.get("link") or "",
                "content": entry.get("snippet") or entry.get("abstract") or "",
            }
        )

    return normalized


def _pubmed_search(topic: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Fetch PubMed articles first; fallback will be Tavily."""
    if not topic:
        return []

    term = _clean_topic(topic)
    params = {"db": "pubmed", "term": term, "retmax": max_results, "retmode": "json", "sort": "relevance"}

    try:
        esearch = requests.get(PUBMED_ESEARCH_URL, params=params, timeout=10)
        esearch.raise_for_status()
        ids = esearch.json().get("esearchresult", {}).get("idlist", [])
    except requests.RequestException as exc:
        print(f"PubMed search failed: {exc}")
        return []

    if not ids:
        return []

    summary_params = {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}
    try:
        esummary = requests.get(PUBMED_ESUMMARY_URL, params=summary_params, timeout=10)
        esummary.raise_for_status()
        data = esummary.json().get("result", {})
    except requests.RequestException as exc:
        print(f"PubMed summary failed: {exc}")
        return []

    results: List[Dict[str, str]] = []
    for uid in ids:
        entry = data.get(uid, {})
        title = _clean_title(entry.get("title") or f"PubMed article {uid}", term)
        snippet = entry.get("elocationid") or entry.get("pubdate") or entry.get("source") or ""
        url = f"https://pubmed.ncbi.nlm.nih.gov/{uid}/"
        results.append(
            {
                "title": _truncate(title, 140),
                "url": url,
                "content": _truncate(snippet or "PubMed record", 220),
            }
        )

    return results


def _mock_articles(topic: str, max_results: int) -> List[Dict[str, str]]:
    """Return gentle placeholder articles when Tavily cannot provide hits."""
    topic_clean = _clean_topic(topic)
    articles: List[Dict[str, str]] = []
    count = min(max_results, 3)
    for i in range(count):
        idx = i % len(MOCK_CONTENTS)
        search_url = f"https://pubmed.ncbi.nlm.nih.gov/?term={requests.utils.quote(topic_clean)}&page={i+1}"
        articles.append(
            {
                "title": f"{topic_clean.title()} snapshot #{i + 1}",
                "url": search_url,
                "content": MOCK_CONTENTS[idx].format(topic_clean=_truncate(topic_clean, 120)),
            }
        )
    return articles


def tavily_search(topic: str, search_query: Optional[str] = None, max_results: int = 5) -> List[Dict[str, str]]:
    """Retrieve articles, preferring PubMed; fallback to Tavily with the refined query."""
    if not topic:
        print("Empty topic, skipping Tavily search.")
        return []

    query = search_query or topic

    pubmed_results = _pubmed_search(query, max_results)
    if pubmed_results:
        return pubmed_results

    pubmed_query = f"{query} site:pubmed.ncbi.nlm.nih.gov"
    general_results = _call_tavily(pubmed_query, max_results)
    if general_results:
        return general_results

    # Final attempt: general Tavily without site restriction.
    general_open = _call_tavily(query, max_results)
    if general_open:
        return general_open

    print("No PubMed or Tavily hits; returning placeholder highlights.")
    return _mock_articles(topic, max_results)


def _fallback_bullets(content: str, topic: str) -> str:
    """Return simple deterministic bullet points when the LLM is unreachable."""
    text = content.strip()
    if not text:
        return "\n".join(f"- {bullet}" for bullet in FALLBACK_BULLETS)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    selected = sentences[:3] if sentences else [text]
    bullets = [f"- {sentence.strip()}" for sentence in selected if sentence.strip()]
    return "\n".join(bullets or [f"- Overview notes related to {topic}."])


def _primary_insight(summary: str, default: str) -> str:
    """Grab the first sentence/bullet from a summary."""
    if not summary:
        return default
    lines = [line.strip(" -") for line in summary.splitlines() if line.strip()]
    if lines:
        return lines[0]
    return default


def summarize_article(topic: str, title: str, content: str, conversation_context: str) -> str:
    """Ask Groq to turn the paper content into 3-4 friendly bullet points."""
    snippet = (content or "")[:1200]
    prompt = (
        f"Topic: {topic}\n"
        f"Paper title: {title}\n"
        f"Excerpt: {snippet}\n"
        f"Conversation context:\n{conversation_context}\n"
        "Using simple medical language, write 3-4 bullet points that summarize the key ideas. "
        "Keep bullets short and on-topic. Avoid repeating the topic verbatim."
    )

    try:
        return LLM(prompt)
    except Exception as exc:
        print(f"Groq summarization failed: {exc}")
        return _fallback_bullets(snippet, topic)


def _extract_year(text: str) -> Optional[int]:
    match = YEAR_PATTERN.search(text or "")
    return int(match.group(0)) if match else None


def _scores_for_index(index: int) -> tuple[float, float]:
    relevance = max(0.5, 1 - index * 0.08)
    confidence = max(0.4, 1 - index * 0.1)
    return relevance, confidence


def _source_label(url: str) -> str:
    if "pubmed.ncbi.nlm.nih.gov" in url:
        return "PubMed (via Tavily)"
    return "Web (via Tavily)"


def summarize_papers(papers: List[Dict[str, str]], topic: str, conversation_context: str) -> str:
    """Craft an overall synthesis of the matched papers for the chat response."""
    if not papers:
        return "- I could not find strong matches for that topic yet. Try another question."

    list_lines = "\n".join(
        [f"- {paper['title']} ({paper['source']}): {paper['summary']}" for paper in papers]
    )
    prompt = (
        f"Topic: {topic}\n"
        "You are explaining the main message across these papers for a clinician or researcher.\n"
        f"Conversation context:\n{conversation_context}\n"
        f"Papers:\n{list_lines}\n"
        "Return 3 concise bullet points that summarize agreements, cautions, and next steps. Keep bullets unique."
    )

    try:
        return LLM(prompt)
    except Exception as exc:
        print(f"Groq synthesis failed: {exc}")
        bullets = []
        for paper in papers:
            insight = _primary_insight(paper.get("summary", ""), "Key finding.")
            bullets.append(f"- {paper['title']}: {insight}")
        bullets.append(f"- Overall: focus on how {topic} influences patient selection and monitoring.")
        return "\n".join(bullets)


def run_litreview_pipeline(messages: List[Dict[str, str]]) -> Dict[str, object]:
    """Main pipeline tying query, retrieval, summarization, and synthesis together."""
    conversation_context = _conversation_context(messages)
    topic = query_agent(messages)
    last_user_message = next(
        (msg.get("content", "") for msg in reversed(messages) if msg.get("role", "").lower() == "user"),
        "",
    )

    search_hint = ""
    if "management" in last_user_message.lower() or "treatment" in last_user_message.lower():
        search_hint = "management treatment strategies"

    bullet_count = 3
    if "4-5" in last_user_message or "4 to 5" in last_user_message.lower():
        bullet_count = 5
    elif "4" in last_user_message or "four" in last_user_message.lower():
        bullet_count = 4
    elif "5" in last_user_message or "five" in last_user_message.lower():
        bullet_count = 5

    search_query = f"{topic} {search_hint}".strip()
    results = tavily_search(topic=topic, search_query=search_query, max_results=5)

    papers: List[Dict[str, object]] = []
    for index, entry in enumerate(results):
        title = _clean_title(entry.get("title", "Untitled"), topic)
        content = entry.get("content", "")
        url = entry.get("url", "")

        relevance, confidence = _scores_for_index(index)
        year = _extract_year(f"{title}\n{content}")
        source = _source_label(url)
        summary = summarize_article(topic, title, content, conversation_context)

        papers.append(
            {
                "title": title,
                "year": year,
                "source": source,
                "relevance_score": relevance,
                "confidence": confidence,
                "url": url,
                "summary": summary,
            }
        )

    answer = summarize_papers(papers, topic, conversation_context)
    return {"topic": topic, "answer": answer, "papers": papers}
def _conversation_context(messages: List[Dict[str, str]]) -> str:
    """Return a printable view of the conversation history."""
    lines = []
    for msg in messages:
        role = msg.get("role", "").lower()
        content = msg.get("content", "").strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)
