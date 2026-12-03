import React, { useState, useEffect, useRef } from "react";
import {
  Send,
  Sparkles,
  LoaderCircle,
  Trash2,
  User,
} from "lucide-react";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import "./AgentChat.css";

const API = "http://localhost:8000";

const suggestions = {
  screenwriter: [
    "Improve my story concept",
    "Suggest a powerful opening scene",
    "Develop my main characters",
  ],
  director: [
    "Suggest a creative visual treatment",
    "How can I shoot a romantic scene on a low budget?",
    "Help me direct my actors",
  ],
  cinematographer: [
    "Suggest an affordable camera setup",
    "Create a cinematic lighting plan",
    "Suggest camera movements for my film",
  ],
  producer: [
    "How can I reduce production costs?",
    "Suggest a practical shooting schedule",
    "Help me optimise my budget",
  ],
};

export default function AgentChat({
  agent,
  agentKey,
  production,
}) {
  const storageKey = `cinecrew-chat-${production?.id || "general"}-${agentKey}`;

  const [messages, setMessages] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(storageKey)) || [];
    } catch {
      return [];
    }
  });

  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const bottomRef = useRef(null);
  const requestLock = useRef(false);
  const controllerRef = useRef(null);

  const Icon = agent.icon;

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(messages));
    } catch {
      // Chat remains available in the current session.
    }

    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
    });
  }, [messages, loading, storageKey]);

  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  async function sendMessage(value) {
    const text = value.trim();

    if (!text || requestLock.current) return;

    requestLock.current = true;

    const history = messages.slice(-6);

    setMessages((previous) => [
      ...previous,
      { role: "user", content: text },
    ]);

    setMessage("");
    setError("");
    setLoading(true);

    const controller = new AbortController();
    controllerRef.current = controller;

    const context = production
      ? {
          title: production.title,
          genre: production.genre,
          story: production.story,
          budget: Number(production.budget) || 0,
          screenplay: production.results?.screenplay || "",
          direction: production.results?.direction || "",
          cinematography:
            production.results?.cinematography || "",
          production: production.results?.production || "",
        }
      : {};

    const conversation = history
      .map((item) => `${item.role}: ${item.content}`)
      .join("\n");

    const fullMessage = `
Previous conversation:
${conversation || "No previous conversation."}

Current filmmaker question:
${text}

Answer the current question directly.
`;

    try {
      const response = await fetch(`${API}/api/agent/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        signal: controller.signal,
        body: JSON.stringify({
          agent: agentKey,
          message: fullMessage,
          context: context,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail || "Chat request failed")
        );
      }

      if (typeof data.response !== "string") {
        throw new Error("Invalid response from AI agent.");
      }

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: data.response,
          executionTime: data.execution_time,
        },
      ]);
    } catch (err) {
      if (err.name !== "AbortError") {
        setError(err.message || "Unable to connect to your AI agent.");
        setMessage(text);
      }
    } finally {
      setLoading(false);
      requestLock.current = false;
    }
  }

  function clearChat() {
    setMessages([]);
    setError("");
    localStorage.removeItem(storageKey);
  }

  return (
    <div className="ac-container">
      <div className="ac-header">
        <div className="ac-agent-icon">
          <Icon size={25} strokeWidth={1.5} />
        </div>

        <div className="ac-agent-info">
          <span className="ac-eyebrow">
            CREATIVE CONSULTATION
          </span>

          <h3>{agent.name}</h3>

          <p>
            <span className="ac-status-dot" />
            AI Creative Collaborator
          </p>
        </div>

        <button
          className="ac-clear"
          title="Clear conversation"
          aria-label="Clear conversation"
          disabled={loading}
          onClick={clearChat}
        >
          <Trash2 size={18} />
        </button>
      </div>

      <div className="ac-project">
        <Sparkles size={14} />

        {production
          ? `Production context: ${production.title}`
          : "General creative consultation"}
      </div>

      <div className="ac-messages">
        {messages.length === 0 && (
          <div className="ac-welcome">
            <div className="ac-welcome-icon">
              <Icon size={34} strokeWidth={1.2} />
            </div>

            <h2>Every idea starts with a conversation.</h2>

            <p>
              I'm {agent.name.toLowerCase()}, your creative
              collaborator. Let's bring your vision to life.
            </p>

            <div className="ac-suggestions">
              {(suggestions[agentKey] || []).map((item) => (
                <button
                  key={item}
                  disabled={loading}
                  onClick={() => sendMessage(item)}
                >
                  <Sparkles size={14} />
                  {item}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((item, index) => (
          <div
            key={index}
            className={`ac-message ${item.role}`}
          >
            <div className="ac-message-avatar">
              {item.role === "user" ? (
                <User size={17} />
              ) : (
                <Icon size={18} />
              )}
            </div>

            <div className="ac-message-body">
              <span className="ac-message-name">
                {item.role === "user" ? "You" : agent.name}
              </span>

              <div className="ac-bubble">
                {item.role === "assistant" ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {item.content}
                  </ReactMarkdown>
                ) : (
                  item.content
                )}
              </div>

              {item.executionTime != null && (
                <small className="ac-time">
                  Generated in {item.executionTime}s
                </small>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="ac-message assistant">
            <div className="ac-message-avatar">
              <Icon size={18} />
            </div>

            <div className="ac-thinking" role="status">
              <span />
              <span />
              <span />
              <p>{agent.name} is thinking...</p>
            </div>
          </div>
        )}

        {error && (
          <div className="ac-error" role="alert">
            {error}
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      <form
        className="ac-input-area"
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(message);
        }}
      >
        <div className="ac-input-wrapper">
          <textarea
            rows={2}
            value={message}
            disabled={loading}
            placeholder={`Ask ${agent.name.toLowerCase()} anything...`}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage(message);
              }
            }}
          />

          <button
            type="submit"
            className="ac-send"
            aria-label="Send message"
            disabled={loading || !message.trim()}
          >
            {loading ? (
              <LoaderCircle size={20} className="ac-spinner" />
            ) : (
              <Send size={19} />
            )}
          </button>
        </div>

        <p className="ac-disclaimer">
          AI creative suggestions may require human review.
          Made for storytellers.
        </p>
      </form>
    </div>
  );
}