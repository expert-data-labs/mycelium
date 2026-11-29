import { createSseParser } from "./sse";
import type { components } from "./types";

type Schemas = components["schemas"];

export type Health = Schemas["HealthResponse"];
export type Graph = Schemas["GraphOut"];
export type GraphNodes = Schemas["GraphNodesOut"];
export type TopicNode = Schemas["NodeOut"];
export type NodeCreate = Schemas["NodeCreate"];
export type NodeUpdate = Schemas["NodeUpdate"];
export type DeleteMode = Schemas["DeleteMode"];
export type DeleteNodeResult = Schemas["DeleteNodeOut"];
export type ChatMessage = Schemas["MessageOut"];
export type ChatStreamEvent = Schemas["ChatStreamEvent"];

/** Base path for API calls; Vite proxies it to FastAPI in dev. */
export const API_BASE = "/api";

/** A failed API call. `code` comes from the server's `{code, message}` body when present. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    body = undefined;
  }
  if (body && typeof body === "object") {
    if ("code" in body && "message" in body) {
      return new ApiError(res.status, String(body.code), String(body.message));
    }
    if ("detail" in body && Array.isArray(body.detail) && body.detail.length > 0) {
      const first: unknown = body.detail[0];
      const msg =
        first && typeof first === "object" && "msg" in first ? String(first.msg) : "Invalid input";
      return new ApiError(res.status, "validation_error", msg);
    }
  }
  return new ApiError(res.status, "http_error", `Request failed (${res.status})`);
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/**
 * GET /health. A 503 still carries a valid body (API up, database down),
 * so both 200 and 503 resolve; anything else is an error.
 */
export async function getHealth(): Promise<Health> {
  const res = await fetch(`${API_BASE}/health`);
  if (res.status !== 200 && res.status !== 503) {
    throw new Error(`GET /health failed with ${res.status}`);
  }
  return (await res.json()) as Health;
}

export const api = {
  listGraphs: () => request<Graph[]>("GET", "/graphs"),
  createGraph: (title: string) => request<Graph>("POST", "/graphs", { title }),
  renameGraph: (graphId: string, title: string) =>
    request<Graph>("PATCH", `/graphs/${graphId}`, { title }),
  deleteGraph: (graphId: string) => request<void>("DELETE", `/graphs/${graphId}`),

  getGraphNodes: (graphId: string) => request<GraphNodes>("GET", `/graphs/${graphId}/nodes`),
  createNode: (graphId: string, body: NodeCreate) =>
    request<TopicNode>("POST", `/graphs/${graphId}/nodes`, body),
  updateNode: (nodeId: string, changes: NodeUpdate) =>
    request<TopicNode>("PATCH", `/nodes/${nodeId}`, changes),
  deleteNode: (nodeId: string, children: DeleteMode) =>
    request<DeleteNodeResult>("DELETE", `/nodes/${nodeId}?children=${children}`),

  listMessages: (nodeId: string) =>
    request<Schemas["MessagesOut"]>("GET", `/nodes/${nodeId}/messages`),
};

/**
 * POST /nodes/{id}/messages and read the reply as server-sent events (ADR 0003).
 *
 * Uses fetch + ReadableStream because EventSource can't send a POST body. Errors before the
 * stream starts (404, 422) throw an ApiError; errors after it starts arrive as `error` events.
 * Aborting `signal` closes the connection, and the server then saves nothing.
 */
export async function streamMessage(
  nodeId: string,
  content: string,
  onEvent: (event: ChatStreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/nodes/${nodeId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ content }),
    signal,
  });
  if (!res.ok) throw await toApiError(res);
  if (!res.body) throw new ApiError(res.status, "no_stream", "The server didn't send a stream.");

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  const parse = createSseParser();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    for (const data of parse(value)) onEvent(JSON.parse(data) as ChatStreamEvent);
  }
}
