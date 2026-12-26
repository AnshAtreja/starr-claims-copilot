import { DECISION_LOOKS } from "@/lib/looks";
import type { Decision } from "@/lib/words";

export function DecisionIcon({ decision }: { decision: Decision }) {
  const { Icon, colour } = DECISION_LOOKS[decision];
  return <Icon aria-hidden className={`size-4 ${colour}`} />;
}
