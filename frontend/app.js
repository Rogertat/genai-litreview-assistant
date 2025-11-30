const chatLog = document.getElementById("chat-log");
const articlesList = document.getElementById("articles-list");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const thinkingIndicator = document.getElementById("thinking-indicator");
const topicDisplay = document.getElementById("current-topic");

const messages = [
  {
    role: "system",
    content: "You are the GenAI Literature Review Assistant. Keep answers short, structured, and easy to scan.",
  },
];

const initialAssistantMessage =
  "Hi, I'm your GenAI Literature Review Assistant. Ask about a drug, disease, or outcome, and I'll fetch and summarize relevant articles with simple scores.";

const scrollChatToBottom = () => {
  chatLog.scrollTop = chatLog.scrollHeight;
};

const createBubbleContent = (text, role) => {
  const trimmed = (text || "").trim();
  if (!trimmed) {
    const emptyParagraph = document.createElement("p");
    emptyParagraph.textContent = "";
    return emptyParagraph;
  }
  const lines = trimmed.split(/\n+/).map((line) => line.trim()).filter(Boolean);
  const bulletLines = lines.filter((line) => line.startsWith("-"));
  if (role === "assistant" && bulletLines.length >= Math.max(2, Math.floor(lines.length / 2))) {
    const list = document.createElement("ul");
    list.className = "summary-list";
    bulletLines.forEach((line) => {
      const item = document.createElement("li");
      item.textContent = line.replace(/^-+\s*/, "");
      list.appendChild(item);
    });
    return list;
  }
  const paragraph = document.createElement("p");
  paragraph.textContent = trimmed;
  return paragraph;
};

const addBubble = (role, text) => {
  const bubble = document.createElement("div");
  bubble.classList.add("chat-bubble", "message", role === "user" ? "user" : "bot");
  bubble.appendChild(createBubbleContent(text, role));
  chatLog.appendChild(bubble);
  scrollChatToBottom();
};

const formatSummary = (summary) => {
  const trimmed = (summary || "").trim();
  if (!trimmed) {
    const fallback = document.createElement("p");
    fallback.className = "paper-summary";
    fallback.textContent = "Summary will appear here once Groq finishes.";
    return fallback;
  }

  const lines = trimmed.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const bulletLines = lines.filter((line) => line.startsWith("-"));
  if (bulletLines.length) {
    const list = document.createElement("ul");
    list.className = "summary-list";
    bulletLines.forEach((line) => {
      const item = document.createElement("li");
      item.textContent = line.replace(/^-+\s*/, "");
      list.appendChild(item);
    });
    return list;
  }

  const paragraph = document.createElement("p");
  paragraph.className = "paper-summary";
  paragraph.textContent = trimmed;
  return paragraph;
};

const renderArticles = (papers = []) => {
  articlesList.innerHTML = "";
  if (!papers.length) {
    const placeholder = document.createElement("p");
    placeholder.className = "articles-empty";
    placeholder.textContent = "Matches will appear here once the agents finish.";
    articlesList.appendChild(placeholder);
    return;
  }

  papers.forEach((paper, index) => {
    const card = document.createElement("article");
    card.className = "paper-card";

    const heading = document.createElement("div");
    heading.className = "paper-card-heading";

    const title = document.createElement("h3");
    title.textContent = paper.title || "Untitled article";
    heading.appendChild(title);

    if (paper.year) {
      const yearChip = document.createElement("span");
      yearChip.className = "meta-badge year year-chip";
      yearChip.textContent = paper.year;
      heading.appendChild(yearChip);
    }

    const metaRow = document.createElement("div");
    metaRow.className = "meta-row";

    const badge = (text, variant) => {
      const span = document.createElement("span");
      span.className = `meta-badge ${variant}`;
      span.textContent = text;
      return span;
    };

    const relevance = Math.round((paper.relevance_score || 0) * 100);
    const confidence = Math.round((paper.confidence || 0) * 100);
    metaRow.appendChild(badge(`Relevance: ${relevance}%`, "relevance"));
    metaRow.appendChild(badge(`AI confidence: ${confidence}%`, "confidence"));
    metaRow.appendChild(badge(`Source: ${paper.source || "Unknown"}`, "source"));

    const summaryElement = formatSummary(paper.summary);

    const footer = document.createElement("div");
    footer.className = "card-footer";
    const rank = document.createElement("span");
    rank.textContent = `Ranked #${index + 1}`;
    const link = document.createElement("a");
    link.href = paper.url || "#";
    link.target = "_blank";
    link.rel = "noreferrer";
    link.textContent = "View full article";

    footer.appendChild(rank);
    footer.appendChild(link);

    card.appendChild(heading);
    card.appendChild(metaRow);
    card.appendChild(summaryElement);
    card.appendChild(footer);
    articlesList.appendChild(card);
  });
};

const setLoading = (loading) => {
  chatInput.disabled = loading;
  thinkingIndicator.hidden = !loading;
  chatInput.placeholder = loading ? "Fetching insights..." : "Start with a biomedical topic...";
};

const setTopicDisplay = (topic) => {
  topicDisplay.textContent = topic ? `Current topic: ${topic}` : "Current topic: waiting for you to ask a question.";
};

const handleError = () => {
  const errorText = "Sorry, something went wrong while talking to the server.";
  addBubble("assistant", errorText);
  messages.push({ role: "assistant", content: errorText });
};

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text) {
    return;
  }

  addBubble("user", text);
  messages.push({ role: "user", content: text });
  chatInput.value = "";

  setLoading(true);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ messages }),
    });

    const payload = await response.json();
    if (!response.ok) {
      handleError();
      return;
    }

    const answer = payload.answer || "No summary returned.";
    addBubble("assistant", answer);
    messages.push({ role: "assistant", content: answer });
    setTopicDisplay(payload.topic);
    renderArticles(payload.papers || []);
  } catch (err) {
    handleError();
  } finally {
    setLoading(false);
  }
});

// initialize with a friendly assistant message
setTimeout(() => {
  addBubble("assistant", initialAssistantMessage);
  messages.push({ role: "assistant", content: initialAssistantMessage });
}, 0);
