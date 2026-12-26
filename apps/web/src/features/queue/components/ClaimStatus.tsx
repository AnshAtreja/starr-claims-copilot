import {
  CircleAlertIcon,
  CircleCheckIcon,
  ClockIcon,
  type LucideIcon,
  RefreshCwIcon,
  SendIcon,
} from "lucide-react";
import { IconText } from "@/components/IconText";
import { Progress } from "@/components/ui/progress";
import type { QueueItem } from "../api/queue";

interface Look {
  words: string;
  icon: LucideIcon;
  colour: string;
}

const GIVEN_UP: Look = { words: "Did not take it", icon: CircleAlertIcon, colour: "text-red" };
const LOOKS: Partial<Record<string, Look>> = {
  received: { words: "Waiting to be read", icon: ClockIcon, colour: "text-muted-foreground" },
  failed: { words: "Could not be read", icon: CircleAlertIcon, colour: "text-red" },
  decided: { words: "On its way", icon: SendIcon, colour: "text-blue" },
  synced: { words: "Has the decision", icon: CircleCheckIcon, colour: "text-green" },
  sync_retrying: {
    words: "Not answering, will try again",
    icon: RefreshCwIcon,
    colour: "text-amber",
  },
};

/** Where a claim is, before it can be decided and after it has been. */
export function ClaimStatus({
  item,
}: {
  item: Pick<QueueItem, "status" | "progress" | "given_up">;
}) {
  if (item.status === "processing") {
    return (
      <span className="flex items-center gap-3">
        <Progress value={item.progress} aria-label="Read so far" className="w-32" />
        Being read
      </span>
    );
  }
  const look = item.given_up ? GIVEN_UP : LOOKS[item.status];
  if (!look) return item.status;
  return (
    <IconText icon={look.icon} colour={look.colour}>
      {look.words}
    </IconText>
  );
}
