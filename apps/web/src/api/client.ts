import type { components } from "./types";

export type Health = components["schemas"]["HealthResponse"];

/** Base path for API calls; Vite proxies it to FastAPI in dev. */
export const API_BASE = "/api";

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
