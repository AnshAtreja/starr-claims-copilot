import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect } from "react";
import { QUEUE } from "@/features/queue/api/queue";
import { api, send } from "@/lib/api";
import { refetch } from "@/lib/refetch";
import type { Claim } from "../types";

export const claimKey = (id: string) => ["claim", id];
const path = (id: string) => ({ params: { path: { claim_id: id } } });

const REFRESH_MS: Partial<Record<string, number>> = {
  received: 1_500,
  processing: 1_500,
  ready: 20_000, // somebody else may open or decide it
  in_review: 20_000,
  decided: 1_500, // until the core system has the decision
  sync_retrying: 5_000,
};

export function useClaim(id: string) {
  return useQuery({
    queryKey: claimKey(id),
    queryFn: () => send(api.GET("/api/claims/{claim_id}", path(id))),
    refetchInterval: ({ state }) => REFRESH_MS[state.data?.status ?? ""] ?? false,
  });
}

/** What happened to the claim, the latest first, some entries at a time. Every change of status adds
 * something to it. */
export function useHistory({ id, status }: Claim) {
  return useInfiniteQuery({
    queryKey: [...claimKey(id), "history", status],
    queryFn: ({ pageParam }) => {
      const params = { ...path(id).params, query: { before: pageParam } };
      return send(api.GET("/api/claims/{claim_id}/audit", { params }));
    },
    initialPageParam: null as number | null,
    getNextPageParam: ({ entries, has_earlier }) => (has_earlier ? entries.at(-1)?.id : null),
    placeholderData: keepPreviousData,
  });
}

/** Tells the server that the officer has the claim on their screen, once there is a draft to see,
 * and again when it has been worked out anew under their eyes. */
export function useOpened(claim: Claim | undefined) {
  const client = useQueryClient();
  const { mutate } = useMutation({
    mutationFn: (id: string) => send(api.POST("/api/claims/{claim_id}/open", path(id))),
    onSuccess: async (_, id) => {
      await client.invalidateQueries({ queryKey: claimKey(id) });
      await client.invalidateQueries({ queryKey: QUEUE });
    },
  });
  const readable = claim?.draft ? claim.id : null;
  const calculation = claim?.adjudication?.id;
  useEffect(() => {
    if (readable) mutate(readable);
  }, [readable, calculation, mutate]);
}

/** Takes a claim out of the lists. Nothing is erased, so it can be brought back. */
export function useDeleteClaim(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (reason: string) =>
      send(api.POST("/api/claims/{claim_id}/delete", { ...path(id), body: { reason } })),
    onSettled: refetch(client, claimKey(id), QUEUE),
  });
}

export function useRestoreClaim(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(api.POST("/api/claims/{claim_id}/restore", path(id))),
    onSettled: refetch(client, claimKey(id), QUEUE),
  });
}

/** Says whether the claim's hospital is in the network. The claim is then worked out again. */
export function useNetworkAnswer(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (network: boolean) =>
      send(api.PUT("/api/claims/{claim_id}/network", { ...path(id), body: { network } })),
    onSettled: refetch(client, claimKey(id)),
  });
}

export function useRetry(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(api.POST("/api/claims/{claim_id}/retry", path(id))),
    onSettled: refetch(client, claimKey(id)),
  });
}
