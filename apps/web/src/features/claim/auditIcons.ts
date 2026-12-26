import {
  CircleAlertIcon,
  CircleCheckIcon,
  CircleIcon,
  EyeIcon,
  FilePenLineIcon,
  HospitalIcon,
  InboxIcon,
  RefreshCwIcon,
  Trash2Icon,
  TriangleAlertIcon,
  Undo2Icon,
} from "lucide-react";
import { DECISION_LOOKS, type Look } from "@/lib/looks";
import type { Decision } from "@/lib/words";
import type { AuditEntry } from "./types";

const LOOKS: Partial<Record<string, Look>> = {
  claim_received: { Icon: InboxIcon, colour: "text-blue" },
  fraud_signals: { Icon: TriangleAlertIcon, colour: "text-amber" },
  draft_decision: { Icon: FilePenLineIcon, colour: "text-violet" },
  review_started: { Icon: EyeIcon, colour: "text-teal" },
  core_confirmed: { Icon: CircleCheckIcon, colour: "text-green" },
  core_push_failed: { Icon: CircleAlertIcon, colour: "text-red" },
  core_drift: { Icon: RefreshCwIcon, colour: "text-amber" },
  processing_failed: { Icon: CircleAlertIcon, colour: "text-red" },
  claim_deleted: { Icon: Trash2Icon, colour: "text-red" },
  claim_restored: { Icon: Undo2Icon, colour: "text-green" },
  retry_requested: { Icon: RefreshCwIcon, colour: "text-blue" },
  network_set: { Icon: HospitalIcon, colour: "text-teal" },
};

/** The icon of an audit entry. A kind without one here has a plain ring. */
export function auditIcon({ event_type, payload }: AuditEntry): Look {
  if (event_type === "decided") return DECISION_LOOKS[payload.decision as Decision];
  return LOOKS[event_type] ?? { Icon: CircleIcon, colour: "text-muted-foreground" };
}
