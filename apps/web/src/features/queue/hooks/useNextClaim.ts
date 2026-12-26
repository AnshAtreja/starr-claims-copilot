import { useNavigate } from "react-router";
import { useHandOut } from "../api/queue";
import { useQueueLeft } from "./useQueueLeft";

/** The way to the next claim. The server chooses which; `says` tells the officer how it does. */
export function useNextClaim() {
  const { among, state } = useQueueLeft();
  const handOut = useHandOut();
  const navigate = useNavigate();
  const isNarrowed = Boolean(among.draft || among.flagged);

  function open() {
    handOut.mutate(among, {
      onSuccess: ({ id }) => {
        if (id) void navigate(`/claims/${id}`, { state });
      },
    });
  }

  const where = isNarrowed ? " in your filter" : "";
  return {
    open,
    isPending: handOut.isPending,
    problem: handOut.error?.message,
    says:
      handOut.data?.id !== null
        ? `Next is the unopened claim${where} that has waited longest.`
        : `No unopened claim is left${where}. ${
            isNarrowed
              ? "Clear it in the queue to go on with the others."
              : "The queue shows who has the others open."
          }`,
  };
}
