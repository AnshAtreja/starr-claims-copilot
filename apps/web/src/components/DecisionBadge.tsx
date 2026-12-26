import { DecisionIcon } from "@/components/DecisionIcon";
import { Badge } from "@/components/ui/badge";
import { DECISIONS, type Decision } from "@/lib/words";

interface Props {
  decision: Decision;
  isDraft?: boolean; // proposed by the copilot: its outline is dashed until an officer has decided
}

export function DecisionBadge({ decision, isDraft = false }: Props) {
  return (
    <Badge className={isDraft ? "border-dashed border-input" : ""}>
      <DecisionIcon decision={decision} /> {DECISIONS[decision]}
    </Badge>
  );
}
