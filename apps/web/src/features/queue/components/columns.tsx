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
  cell: (item: QueueItem) => ReactNode;
  money?: boolean;
}

const amount = (value: string | null) => (value === null ? null : rupees(value));

const patient: Column = { head: "Patient", cell: (item) => item.patient };
const type: Column = {
  head: "Type",
  cell: (item) => item.claim_type && <ClaimType type={item.claim_type} />,
};
const billed: Column = { head: "Billed", cell: (item) => amount(item.billed), money: true };
const flags: Column = {
  head: "Flags",
  cell: (item) => (
    <span className="flex gap-1.5">
      {item.flags.map((flag) => (
        <FlagBadge key={flag} flag={flag} />
      ))}
    </span>
  ),
};
const waiting: Column = {
  head: "Waiting",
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
      cell: (item) => item.draft_decision && <DecisionBadge decision={item.draft_decision} />,
    },
    { head: "To pay", cell: (item) => amount(item.draft_payable), money: true },
    billed,
    flags,
    { head: "Opened by", cell: (item) => item.reviewer },
  ],
  processing: [waiting, { head: "Progress", cell: (item) => <ClaimStatus item={item} /> }],
  decided: [
    patient,
    type,
    {
      head: "Decision",
      cell: (item) => item.decision && <DecisionBadge decision={item.decision} />,
    },
    { head: "Paid", cell: (item) => amount(item.payable), money: true },
    billed,
    { head: "Decided by", cell: (item) => item.decided_by },
    { head: "On", cell: (item) => item.decided_at && moment(item.decided_at) },
    { head: "Core system", cell: (item) => <ClaimStatus item={item} /> },
  ],
};
