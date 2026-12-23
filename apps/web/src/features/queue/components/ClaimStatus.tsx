import type { QueueItem } from "../api/queue";

const WORDS: Record<string, string> = {
  received: "Waiting to be read",
  failed: "Could not be read",
  decided: "On its way",
  synced: "Has the decision",
  sync_retrying: "Not answering, will try again",
};

/** Where a claim is, before it can be decided and after it has been. */
export function ClaimStatus({ item }: { item: Pick<QueueItem, "status" | "progress"> }) {
  if (item.status === "processing") {
    return (
      <span className="flex items-center gap-3">
        <progress value={item.progress} max={100} className="h-2 w-32 accent-ink">
          {item.progress}%
        </progress>
        Being read
      </span>
    );
  }
  const trouble = item.status === "failed" || item.status === "sync_retrying";
  return (
    <span className={trouble ? "font-medium text-pencil" : ""}>
      {WORDS[item.status] ?? item.status}
    </span>
  );
}
