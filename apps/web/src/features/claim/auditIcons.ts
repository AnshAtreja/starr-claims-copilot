import {
  CalculatorIcon,
  CircleAlertIcon,
  CircleCheckIcon,
  CircleIcon,
  EyeIcon,
  FilePenLineIcon,
  HospitalIcon,
  InboxIcon,
  type LucideIcon,
  MessageCircleQuestionMarkIcon,
  RefreshCwIcon,
  StampIcon,
  Trash2Icon,
  TriangleAlertIcon,
  Undo2Icon,
} from "lucide-react";

interface Look {
  Icon: LucideIcon;
  colour: string;
}

const LOOKS: Partial<Record<string, Look>> = {
  claim_received: { Icon: InboxIcon, colour: "text-blue" },
  fraud_signals: { Icon: TriangleAlertIcon, colour: "text-amber" },
  adjudicated: { Icon: CalculatorIcon, colour: "text-violet" },
  draft_decision: { Icon: FilePenLineIcon, colour: "text-violet" },
  claim_opened: { Icon: EyeIcon, colour: "text-teal" },
  decided: { Icon: StampIcon, colour: "text-green" },
  core_confirmed: { Icon: CircleCheckIcon, colour: "text-green" },
  core_push_failed: { Icon: CircleAlertIcon, colour: "text-red" },
  core_drift: { Icon: RefreshCwIcon, colour: "text-amber" },
  processing_failed: { Icon: CircleAlertIcon, colour: "text-red" },
  claim_deleted: { Icon: Trash2Icon, colour: "text-red" },
  claim_restored: { Icon: Undo2Icon, colour: "text-green" },
  retry_requested: { Icon: RefreshCwIcon, colour: "text-blue" },
  network_set: { Icon: HospitalIcon, colour: "text-teal" },
  question_asked: { Icon: MessageCircleQuestionMarkIcon, colour: "text-blue" },
  question_answered: { Icon: MessageCircleQuestionMarkIcon, colour: "text-violet" },
  question_unanswered: { Icon: CircleAlertIcon, colour: "text-amber" },
};

/** The icon of an audit entry. A kind the server adds later has a plain ring. */
export function auditIcon(eventType: string): Look {
  return LOOKS[eventType] ?? { Icon: CircleIcon, colour: "text-muted-foreground" };
}
