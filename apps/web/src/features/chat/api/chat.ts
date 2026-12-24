import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { claimKey } from "@/features/claim/api/claim";
import { api, send } from "@/lib/api";
import type { Chat } from "../types";

const chatKey = (claimId: string) => [...claimKey(claimId), "questions"];
const path = (claimId: string) => ({ params: { path: { claim_id: claimId } } });
const waiting = (chat: Chat) => chat.questions.filter((question) => question.waiting).length;
const closed = (chat: Chat) => chat.questions.length - waiting(chat);

/** All that was asked about the claim. While a question waits, its answer is looked for every
 * second; once it is there, the claim's history has something new as well. */
export function useChat(claimId: string) {
  const client = useQueryClient();
  return useQuery({
    queryKey: chatKey(claimId),
    queryFn: async () => {
      const before = client.getQueryData<Chat>(chatKey(claimId));
      const chat = await send(api.GET("/api/claims/{claim_id}/questions", path(claimId)));
      if (before && closed(chat) > closed(before))
        void client.invalidateQueries({ queryKey: [...claimKey(claimId), "history"] });
      return chat;
    },
    refetchInterval: ({ state }) => (state.data && waiting(state.data) ? 1_000 : false),
  });
}

export function useAsk(claimId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (question: string) =>
      send(api.POST("/api/claims/{claim_id}/questions", { ...path(claimId), body: { question } })),
    // Also when it was refused: a colleague may have asked in the meantime.
    onSettled: () => client.invalidateQueries({ queryKey: chatKey(claimId) }),
  });
}
