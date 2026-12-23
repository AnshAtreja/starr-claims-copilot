import { CircleCheckIcon, CircleQuestionMarkIcon, CircleXIcon, ContrastIcon } from "lucide-react";
import type { Decision } from "@/lib/words";

/** Half a disc pays a part. */
const LOOKS = {
  approve: { Icon: CircleCheckIcon, colour: "text-green" },
  partial: { Icon: ContrastIcon, colour: "text-green" },
  reject: { Icon: CircleXIcon, colour: "text-red" },
  query: { Icon: CircleQuestionMarkIcon, colour: "text-blue" },
};

export function DecisionIcon({ decision }: { decision: Decision }) {
  const { Icon, colour } = LOOKS[decision];
  return <Icon aria-hidden className={`size-4 ${colour}`} />;
}
