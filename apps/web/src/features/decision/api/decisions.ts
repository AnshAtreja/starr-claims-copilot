import { useMutation, useQueryClient } from "@tanstack/react-query";
import { claimKey } from "@/features/claim/api/claim";
import { QUEUE } from "@/features/queue/api/queue";
import { api, type Schemas, send } from "@/lib/api";
import { refetch } from "@/lib/refetch";

export type Action = Schemas["Action"];
export type ReasonCode = Schemas["ReasonCode"];
export type DecisionRequest = Schemas["DecisionRequest"];

export function useDecide(claimId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: DecisionRequest) =>
      send(
        api.POST("/api/claims/{claim_id}/decisions", {
          params: { path: { claim_id: claimId } },
          body,
        }),
      ),
    onSettled: refetch(client, claimKey(claimId), QUEUE),
  });
}
