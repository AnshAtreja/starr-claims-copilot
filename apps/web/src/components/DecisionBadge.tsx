import { DecisionIcon } from "@/components/DecisionIcon";
import { Badge } from "@/components/ui/badge";
import { DECISIONS, type Decision } from "@/lib/words";

export function DecisionBadge({ decision }: { decision: Decision }) {
  return (
    <Badge>
      <DecisionIcon decision={decision} /> {DECISIONS[decision]}
    </Badge>
  );
}
