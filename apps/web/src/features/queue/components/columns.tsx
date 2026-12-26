import { ClockAlertIcon } from "lucide-react";
import type { ReactNode } from "react";
import { ClaimType } from "@/components/ClaimType";
import { DecisionBadge } from "@/components/DecisionBadge";
import { FlagBadge } from "@/components/FlagBadge";
import { IconText } from "@/components/IconText";
import { duration, moment, rupees, secondsSince } from "@/lib/format";
import type { QueueItem, View } from "../api/queue";
import { ClaimStatus } from "./ClaimStatus";

export interface Column {
  head: string;
  area: string; // its place in LINES
  cell: (item: QueueItem) => ReactNode;
  money?: boolean;
  className?: string;
}

/** Where there is no room for all the columns, a claim is a few lines: on a phone, and from `md` on
 * a tablet or in half a screen. A line without a value takes no room. */
export const LINES: Record<View, string> = {
  open: "[grid-template-areas:'claim_patient_amount'_'type_time_decision'_'flags_flags_flags'_'officer_officer_officer'] md:[grid-template-areas:'claim_patient_flags_amount'_'type_time_officer_decision']",
  processing:
    "[grid-template-areas:'claim_time_time'_'status_status_status'] md:[grid-template-areas:'claim_time_status_status']",
  decided:
    "[grid-template-areas:'claim_patient_amount'_'time_officer_decision'_'status_status_status'] md:[grid-template-areas:'claim_patient_status_amount'_'type_officer_time_decision']",
  deleted:
    "[grid-template-areas:'claim_patient_time'_'type_type_type'] md:[grid-template-areas:'claim_patient_type_time']",
};

const amount = (value: string | null) => (value === null ? null : rupees(value));

/** For a value that says too little where its column's name is gone. */
const named = (name: string, value: ReactNode) =>
  value && (
    <>
      <span className="text-muted-foreground columns:hidden">{name}</span> {value}
    </>
  );

const patient: Column = {
  head: "Patient",
  area: "patient",
  cell: (item) => item.patient,
};
const type: Column = {
  head: "Type",
  area: "type",
  cell: (item) => item.claim_type && <ClaimType type={item.claim_type} />,
};
const billed: Column = {
  head: "Billed",
  area: "billed",
  cell: (item) => amount(item.billed),
  money: true,
  className: "max-columns:sr-only",
};
const flags: Column = {
  head: "Flags",
  area: "flags",
  cell: (item) =>
    item.flags.length > 0 && (
      <span className="flex flex-wrap gap-1.5">
        {item.flags.map((flag) => (
          <FlagBadge key={flag} flag={flag} />
        ))}
      </span>
    ),
};
const waiting: Column = {
  head: "Waiting",
  area: "time",
  cell: (item) => {
    const time = duration(secondsSince(item.received_at));
    if (!item.late) return time;
    return (
      <IconText icon={ClockAlertIcon} colour="text-red">
        {time}, late
      </IconText>
    );
  },
};

/** What each view shows after the claim id. */
export const COLUMNS: Record<View, Column[]> = {
  open: [
    patient,
    type,
    waiting,
    {
      head: "Draft",
      area: "decision",
      cell: (item) =>
        item.draft_decision && <DecisionBadge decision={item.draft_decision} isDraft />,
      className: "max-columns:text-right",
    },
    {
      head: "To pay",
      area: "amount",
      cell: (item) => amount(item.draft_payable),
      money: true,
    },
    billed,
    flags,
    {
      head: "Opened by",
      area: "officer",
      cell: (item) => named("Opened by", item.reviewer),
      className: "max-columns:text-muted-foreground",
    },
  ],
  processing: [
    waiting,
    { head: "Progress", area: "status", cell: (item) => <ClaimStatus item={item} /> },
  ],
  decided: [
    patient,
    { ...type, className: "max-md:sr-only" },
    {
      head: "Decision",
      area: "decision",
      cell: (item) => item.decision && <DecisionBadge decision={item.decision} />,
      className: "max-columns:text-right",
    },
    { head: "Paid", area: "amount", cell: (item) => amount(item.payable), money: true },
    billed,
    {
      head: "Decided by",
      area: "officer",
      cell: (item) => named("by", item.decided_by),
      className: "max-columns:text-muted-foreground",
    },
    { head: "On", area: "time", cell: (item) => item.decided_at && moment(item.decided_at) },
    {
      head: "Core system",
      area: "status",
      cell: (item) => named("Core system", <ClaimStatus item={item} />),
    },
  ],
  deleted: [
    patient,
    type,
    billed,
    {
      head: "Received",
      area: "time",
      cell: (item) => named("Received", moment(item.received_at)),
      className: "max-columns:text-right",
    },
  ],
};
