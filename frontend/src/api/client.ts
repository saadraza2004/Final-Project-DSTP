import type {
  DashboardSummary,
  HealthStatus,
  StreamEvent,
  ThreadHistoryResponse,
  ThreadSummary,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  getHealth: () => jsonFetch<HealthStatus>("/health"),
  listThreads: () => jsonFetch<ThreadSummary[]>("/threads"),
  getThread: (threadId: string) =>
    jsonFetch<ThreadHistoryResponse>(`/threads/${encodeURIComponent(threadId)}`),
  deleteThread: (threadId: string) =>
    jsonFetch<{ deleted: boolean }>(`/threads/${encodeURIComponent(threadId)}`, {
      method: "DELETE",
    }),
  getDashboardSummary: () => jsonFetch<DashboardSummary>("/dashboard/summary"),
  resetDemoDatabase: () =>
    jsonFetch<{ reset: boolean }>("/dashboard/reset", { method: "POST" }),

  async streamChat(params: {
    message: string;
    threadId?: string | null;
    onEvent: (event: StreamEvent) => void;
    signal?: AbortSignal;
  }): Promise<void> {
    const res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: params.message,
        thread_id: params.threadId || null,
      }),
      signal: params.signal,
    });

    if (!res.ok || !res.body) {
      const text = await res.text();
      throw new Error(text || `Streaming request failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line.startsWith("data: ")) continue;
        const jsonStr = line.slice(6);
        if (!jsonStr) continue;
        try {
          const parsed = JSON.parse(jsonStr) as StreamEvent;
          params.onEvent(parsed);
        } catch {
          // Ignore malformed chunk
        }
      }
    }
  },
};
