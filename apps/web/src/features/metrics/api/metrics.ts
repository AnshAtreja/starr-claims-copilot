import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, type Schemas, send } from "@/lib/api";

export type Metrics = Schemas["PilotMetrics"];

export function useMetrics(days: number) {
  return useQuery({
    queryKey: ["metrics", days],
    queryFn: () => send(api.GET("/api/metrics", { params: { query: { days } } })),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
}

/** Recomputes the seal of every audit entry, so it runs when asked and not by itself. */
export function useAuditCheck() {
  return useQuery({
    queryKey: ["audit-check"],
    queryFn: () => send(api.GET("/api/audit/check")),
    enabled: false,
  });
}
