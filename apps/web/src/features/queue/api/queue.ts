import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
const KEPT_MS = 60 * 60_000; // so it is there at once, at the same place, after a long look at a claim
const REFRESH_MS: Record<View, number> = {
  open: 15_000,
  processing: 2_000,
  decided: 5_000,
  deleted: 15_000,
};

export function useQueue(filter: QueueFilter, pageSize: number) {
  return useQuery({
    queryKey: [...QUEUE, filter, pageSize],
    queryFn: async () => {
      const query = { ...filter, page_size: pageSize };
      const found = await send(api.GET("/api/claims", { params: { query } }));
      return { ...found, view: filter.view };
    },
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS[filter.view],
    gcTime: KEPT_MS,
  });
}

/** Asks for the next claim. Officers who work side by side never get the same one: the server gives
 * each claim to one of them, and marks it as opened by them. */
export function useHandOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (among: Pick<QueueFilter, "draft" | "flagged">) =>
      send(api.POST("/api/claims/next", { body: among })),
    onSuccess: () => void client.invalidateQueries({ queryKey: QUEUE }),
  });
}
