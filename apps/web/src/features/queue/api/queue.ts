import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, type Schemas, send } from "@/lib/api";
import type { Decision } from "@/lib/words";

export type View = Schemas["View"];
export type QueueItem = Schemas["QueueItem"];

export interface QueueFilter {
  view: View;
  search: string;
  draft: Decision | null;
  flagged: boolean;
  page: number;
}

export const QUEUE = ["queue"];
const REFRESH_MS: Record<View, number> = { open: 15_000, processing: 2_000, decided: 5_000 };

export function useQueue(filter: QueueFilter) {
  return useQuery({
    queryKey: [...QUEUE, filter],
    queryFn: () => send(api.GET("/api/claims", { params: { query: filter } })),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS[filter.view],
  });
}

/** The claim that has waited longest of those that nobody has opened: officers who work side by side
 * are not sent to the same one. */
export function useNextClaim(claimId: string) {
  return useQuery({
    queryKey: [...QUEUE, "next", claimId],
    queryFn: () => send(api.GET("/api/claims", { params: { query: { view: "open" } } })),
    select: ({ items }) =>
      items.find(({ id, status }) => id !== claimId && status === "ready") ?? null,
  });
}
