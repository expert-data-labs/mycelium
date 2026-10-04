import { useQuery } from "@tanstack/react-query";

import { getHealth } from "./api/client";

export function App() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 5_000,
    retry: false,
  });

  let apiLabel = "checking…";
  let dbLabel = "checking…";
  if (health.isError) {
    apiLabel = "unreachable";
    dbLabel = "unknown";
  } else if (health.data) {
    apiLabel = "healthy";
    dbLabel = health.data.database;
  }

  return (
    <main>
      <h1>Mycelium</h1>
      <p role="status" aria-live="polite">
        API: {apiLabel} · DB: {dbLabel}
      </p>
    </main>
  );
}
