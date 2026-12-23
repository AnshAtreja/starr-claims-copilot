import { useMutation, useQueryClient } from "@tanstack/react-query";
import { claimKey } from "@/features/claim/api/claim";
import { QUEUE } from "@/features/queue/api/queue";
import { api, type Schemas, send } from "@/lib/api";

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
    // Also when it was refused: somebody else may have decided the claim in the meantime.
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: claimKey(claimId) });
      await client.invalidateQueries({ queryKey: QUEUE });
    },
  });
}
