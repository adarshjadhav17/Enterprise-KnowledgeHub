import { useState } from "react";
import { useChatRun } from "../hooks/useChatRun";
import { useUsers } from "../hooks/useUsers";
import { useVoiceInput } from "../hooks/useVoiceInput";
import PersonaSelector from "../components/PersonaSelector";
import AgentStatusRow from "../components/AgentStatusRow";
import AnswerCard from "../components/AnswerCard";
import type { FinalAnswer } from "../types";

const SUGGESTIONS = [
  "How do I set up VPN access?",
  "What is the expense reimbursement process?",
  "What is our remote work policy?",
];

const CHAT_STORAGE_KEY = "enterprise-knowledgehub:chat";

interface StoredChat {
  selectedUserId: string | null;
  submittedQuery: string | null;
}

function loadStoredChat(): StoredChat {
  try {
    const raw = sessionStorage.getItem(CHAT_STORAGE_KEY);
    return raw ? JSON.parse(raw) as StoredChat : { selectedUserId: null, submittedQuery: null };
  } catch {
    return { selectedUserId: null, submittedQuery: null };
  }
}

function saveStoredChat(update: Partial<StoredChat>) {
  const current = loadStoredChat();
  sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify({ ...current, ...update }));
}

export default function Chat() {
  const { users } = useUsers();
  const [storedChat] = useState(loadStoredChat);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(storedChat.selectedUserId);
  const [input, setInput] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState<string | null>(storedChat.submittedQuery);
  const [selectionError, setSelectionError] = useState(false);
  const { events, isRunning, runId, error, start, clear } = useChatRun();
  const voice = useVoiceInput((text) => setInput(text));

  const runCompleted = events.find((e) => e.event_type === "run_completed");
  const finalAnswer = runCompleted?.payload as unknown as FinalAnswer | undefined;
  const queryUnderstood = events.find((e) => e.event_type === "query_understood");

  const handleSubmit = (query: string) => {
    if (!query.trim() || isRunning) return;
    if (!selectedUserId) {
      setInput(query);
      setSelectionError(true);
      return;
    }
    setSelectionError(false);
    setSubmittedQuery(query);
    saveStoredChat({ submittedQuery: query });
    start(query, selectedUserId);
  };

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", maxWidth: 820, margin: "0 auto" }}>
      <div style={{ padding: "16px 24px 0" }}>
        <PersonaSelector
          users={users}
          selectedId={selectedUserId}
          onSelect={(id) => {
            if (id !== selectedUserId) {
              setSubmittedQuery(null);
              setInput("");
              clear();
            }
            setSelectedUserId(id);
            saveStoredChat({ selectedUserId: id, submittedQuery: null });
            setSelectionError(false);
          }}
          disabled={isRunning}
        />
        {selectionError && (
          <div style={{ color: "var(--danger)", fontSize: 12, marginTop: 6 }}>
            Select an employee before searching.
          </div>
        )}
      </div>

      <div className="scrollbar-thin" style={{ flex: 1, overflowY: "auto", padding: "20px 24px" }}>
        {!submittedQuery && (
          <div className="chat-welcome" style={{ marginTop: 40 }}>
            <h1 style={{ fontFamily: "var(--font-display)", fontSize: 28, margin: 0 }}>
              How can I help you today?
            </h1>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 24 }}>
              {SUGGESTIONS.map((s) => (
                <button
                  className="chat-suggestion"
                  key={s}
                  onClick={() => handleSubmit(s)}
                  style={{
                    textAlign: "left", padding: "12px 16px", borderRadius: 12,
                    border: "1px solid var(--border)", background: "var(--bg-panel)",
                    boxShadow: "var(--shadow-soft)",
                    cursor: "pointer", fontSize: 14, color: "var(--ink)",
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {submittedQuery && (
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <div style={{ alignSelf: "flex-end", maxWidth: "80%" }}>
              <div
                style={{
                  background: "var(--accent)", color: "white", padding: "10px 16px",
                  borderRadius: "16px 16px 4px 16px", fontSize: 14.5,
                }}
              >
                {submittedQuery}
              </div>
            </div>

            {queryUnderstood && (
              <div style={{ fontSize: 13, color: "var(--ink-soft)", fontStyle: "italic" }}>
                Query Understanding: {queryUnderstood.message}
              </div>
            )}

            <AgentStatusRow events={events} />
            {events.filter((e) => e.event_type === "agent_completed" && e.payload.unavailable === true)
              .map((e) => (
                <div key={e.agent} role="status" style={{ color: "var(--warning)", fontSize: 14 }}>
                  {e.message}
                </div>
              ))}

            {isRunning && !finalAnswer && (
              <div style={{ fontSize: 13, color: "var(--ink-faint)" }}>
                Searching across sources and checking access… ({events.length} step{events.length === 1 ? "" : "s"} so far)
              </div>
            )}

            {error && (
              <div style={{ padding: 12, borderRadius: 8, background: "var(--permission-soft)", color: "var(--permission)", fontSize: 14 }}>
                {error}
              </div>
            )}

            {finalAnswer && <AnswerCard answer={finalAnswer} events={events} />}

            {runId && (
              <a
                href={`#/flow?run=${runId}`}
                style={{ fontSize: 13, color: "var(--accent)", textDecoration: "none", fontWeight: 600 }}
              >
                View Answer Journey for this run →
              </a>
            )}
          </div>
        )}
      </div>

      <div style={{ padding: "16px 24px 24px", flexShrink: 0 }}>
        <form
          className="chat-composer"
          onSubmit={(e) => {
            e.preventDefault();
            handleSubmit(input);
            setInput("");
          }}
          style={{
            display: "flex", gap: 8, border: "1px solid var(--border-strong)", borderRadius: 16,
            padding: 8, background: "var(--bg-panel)", boxShadow: "var(--shadow-soft)",
          }}
        >
          {voice.supported && (
            <button
              type="button"
              onClick={() => (voice.isListening ? voice.stop() : voice.start())}
              disabled={isRunning}
              title={voice.isListening ? "Stop listening" : "Ask by voice"}
              style={{
                border: "none", borderRadius: 10, width: 40, flexShrink: 0,
                background: voice.isListening ? "var(--permission-soft)" : "var(--bg-subtle)",
                color: voice.isListening ? "var(--permission)" : "var(--ink-soft)",
                cursor: "pointer", fontSize: 16,
              }}
            >
              {voice.isListening ? "●" : "🎤"}
            </button>
          )}
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question…"
            disabled={isRunning}
            style={{
              flex: 1, border: "none", outline: "none", fontSize: 14.5,
              padding: "8px 10px", background: "transparent", color: "var(--ink)",
            }}
          />
          <button
            type="submit"
            disabled={isRunning || !input.trim() || !selectedUserId}
            style={{
              border: "none", borderRadius: 10, padding: "0 18px",
              background: isRunning ? "var(--border-strong)" : "var(--accent)",
              color: "white", fontWeight: 600, fontSize: 14,
              cursor: isRunning ? "default" : "pointer",
            }}
          >
            {isRunning ? "Searching…" : "Ask"}
          </button>
        </form>
      </div>
    </div>
  );
}
