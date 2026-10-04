import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

function stubFetch(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status }))),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("health status", () => {
  it("shows healthy API and connected DB", async () => {
    stubFetch(200, { status: "ok", database: "connected" });
    renderApp();
    expect(await screen.findByText("API: healthy · DB: connected")).toBeInTheDocument();
  });

  it("shows the database as unreachable on 503", async () => {
    stubFetch(503, { status: "degraded", database: "unreachable" });
    renderApp();
    expect(await screen.findByText("API: healthy · DB: unreachable")).toBeInTheDocument();
  });

  it("shows the API as unreachable when the request fails", async () => {
    stubFetch(502, {});
    renderApp();
    expect(await screen.findByText("API: unreachable · DB: unknown")).toBeInTheDocument();
  });
});
