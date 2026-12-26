import {
  CircleCheckIcon,
  CircleXIcon,
  ContrastIcon,
  type LucideIcon,
  MailQuestionMarkIcon,
} from "lucide-react";
import type { Decision } from "./words";

export interface Look {
  Icon: LucideIcon;
  colour: string;
}

/** Half a disc pays a part. A query is a letter: a "?" on its own explains something (Hint.tsx). */
export const DECISION_LOOKS: Record<Decision, Look> = {
  approve: { Icon: CircleCheckIcon, colour: "text-green" },
  partial: { Icon: ContrastIcon, colour: "text-green" },
  reject: { Icon: CircleXIcon, colour: "text-red" },
  query: { Icon: MailQuestionMarkIcon, colour: "text-blue" },
};
