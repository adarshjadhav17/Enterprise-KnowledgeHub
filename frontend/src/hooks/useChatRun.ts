import { useCallback, useEffect, useRef, useState } from "react";
import type { TraceEvent } from "../types";
import { WS_BASE_URL } from "../config";

const RUN_STORAGE_KEY = "enterprise-knowledgehub:last-run";

interface StoredRun {
  events: TraceEvent[];
  runId: string | null;
}

function loadStoredRun(): StoredRun {
  try {
    const raw = sessionStorage.getItem(RUN_STORAGE_KEY);
    return raw ? JSON.parse(raw) as StoredRun : { events: [], runId: null };
  } catch {
    return { events: [], runId: null };
  }
}

interface UseChatRunResult {
  events: TraceEvent[];
  isRunning: boolean;
  runId: string | null;
  error: string | null;
  start: (query: string, userId: string) => void;
  clear: () => void;
}

export function useChatRun(): UseChatRunResult {
  const [storedRun] = useState(loadStoredRun);
  const [events, setEvents] = useState<TraceEvent[]>(storedRun.events);
  const [isRunning, setIsRunning] = useState(false);
  const [runId, setRunId] = useState<string | null>(storedRun.runId);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const disconnect = useCallback(() => {
    const socket = wsRef.current;
    wsRef.current = null;
    if (!socket) return;
    socket.onopen = socket.onmessage = socket.onerror = socket.onclose = null;
    socket.close();
  }, []);

  useEffect(() => disconnect, [disconnect]);

  const clear = useCallback(() => {
    disconnect();
    setEvents([]);
    setIsRunning(false);
    setRunId(null);
    setError(null);
    sessionStorage.removeItem(RUN_STORAGE_KEY);
  }, [disconnect]);

  const start = useCallback((query: string, userId: string) => {
    clear();
    let ws: WebSocket;
    try {
      ws = new WebSocket(`${WS_BASE_URL}/ws/chat`);
    } catch {
      setError("Unable to open the chat connection.");
      return;
    }
    wsRef.current = ws;
    setIsRunning(true);
    const received: TraceEvent[] = [];

    const finish = (message?: string) => {
      if (wsRef.current !== ws) return;
      disconnect();
      if (message) setError(message);
      setIsRunning(false);
    };

    ws.onopen = () => {
      if (wsRef.current === ws) ws.send(JSON.stringify({ query, user_id: userId }));
    };

    ws.onmessage = (msg) => {
      if (wsRef.current !== ws) return;
      let event: TraceEvent;
      try {
        event = JSON.parse(msg.data);
        if (!event || typeof event.run_id !== "string" || typeof event.event_type !== "string" ||
            typeof event.message !== "string" || !event.payload || !Array.isArray(event.guardrails) ||
            !Array.isArray(event.tool_calls)) {
          throw new Error("Invalid event");
        }
      } catch {
        finish("The server sent an invalid chat event.");
        return;
      }
      if (event.event_type === "error") {
        finish(event.message);
        return;
      }
      received.push(event);
      setRunId(event.run_id);
      setEvents([...received]);
      try {
        sessionStorage.setItem(RUN_STORAGE_KEY, JSON.stringify({ events: received, runId: event.run_id }));
      } catch {
        setError("This browser could not save the run for replay.");
      }
      if (event.event_type === "run_completed") finish();
    };

    ws.onerror = () => finish("Connection error — is the backend running?");
    ws.onclose = () => finish("The connection closed before the answer was ready.");
  }, [clear]);

  return { events, isRunning, runId, error, start, clear };
}
