import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QUEUE } from "@/features/queue/api/queue";
import { api, send } from "@/lib/api";

export interface NewClaim {
  claimId: string;
  policyNumber: string;
  network: "" | "true" | "false"; // "": not known
  files: File[];
}

export function useUpload() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (claim: NewClaim) => {
      const form = new FormData();
      form.set("claim_id", claim.claimId);
      form.set("policy_number", claim.policyNumber);
      if (claim.network) form.set("network", claim.network);
      for (const file of claim.files) form.append("files", file);
      // The schema describes the fields; the browser has to write the form itself.
      const body = form as unknown as { claim_id: string; policy_number: string; files: string[] };
      return send(api.POST("/api/claims", { body, bodySerializer: () => form }));
    },
    onSuccess: () => client.invalidateQueries({ queryKey: QUEUE }),
  });
}
