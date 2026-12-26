import { useLocation } from "react-router";
import { readFilter } from "./useQueueFilter";

/** Goes with every link that leads from the queue to a claim: the queue's address, as it was. */
export interface FromQueue {
  queue: string;
}

function isFromQueue(state: unknown): state is FromQueue {
  return typeof state === "object" && state !== null && "queue" in state;
}

/** The queue as the officer left it. It goes along from claim to claim, so the way back leads to the
 * same list, and the next claim is one of those they were working through. */
export function useQueueLeft() {
  const state: unknown = useLocation().state;
  const queue = isFromQueue(state) ? state.queue : "";
  const { view, draft, flagged } = readFilter(new URLSearchParams(queue));
  return {
    to: `/${queue}`,
    state: { queue } satisfies FromQueue,
    // Somebody who was looking at decided claims was not working through a part of the open ones.
    among: view === "open" ? { draft, flagged } : { draft: null, flagged: false },
  };
}
