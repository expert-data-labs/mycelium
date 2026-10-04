import { useQuery } from "@tanstack/react-query";

import { getHealth } from "../api/client";

export function HealthBadge() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 10_000,
    retry: false,
  });

  let apiLabel = "checking…";
  let dbLabel = "checking…";
  let ok = false;
  if (health.isError) {
    apiLabel = "unreachable";
    dbLabel = "unknown";
  } else if (health.data) {
    apiLabel = "healthy";
    dbLabel = health.data.database;
    ok = health.data.database === "connected";
  }

  return (
    <p role="status" aria-live="polite" className="flex items-center gap-2 text-xs text-stone-500">
      <span
        aria-hidden
        className={`inline-block size-2 rounded-full ${ok ? "bg-emerald-500" : "bg-amber-500"}`}
      />
      API: {apiLabel} · DB: {dbLabel}
    </p>
  );
}
