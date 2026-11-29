import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { HealthBadge } from "./HealthBadge";

function renderBadge() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <HealthBadge />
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

describe("HealthBadge", () => {
  it("shows healthy API and connected DB", async () => {
    stubFetch(200, { status: "ok", database: "connected" });
    renderBadge();
    expect(await screen.findByText("API: healthy · DB: connected")).toBeInTheDocument();
  });

  it("shows the database as unreachable on 503", async () => {
    stubFetch(503, { status: "degraded", database: "unreachable" });
    renderBadge();
    expect(await screen.findByText("API: healthy · DB: unreachable")).toBeInTheDocument();
  });

  it("shows the API as unreachable when the request fails", async () => {
    stubFetch(502, {});
    renderBadge();
    expect(await screen.findByText("API: unreachable · DB: unknown")).toBeInTheDocument();
  });
});
