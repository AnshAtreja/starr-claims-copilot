import type { ReactNode } from "react";
import { DecisionMark } from "@/components/ui/DecisionMark";
import { duration, moment, rupees, secondsSince } from "@/lib/format";
import { FLAGS } from "@/lib/words";
import type { QueueItem, View } from "../api/queue";
import { ClaimStatus } from "./ClaimStatus";

export interface Column {
  head: string;
  cell: (item: QueueItem) => ReactNode;
  money?: boolean;
}

const amount = (value: string | null) => (value === null ? null : rupees(value));

const patient: Column = { head: "Patient", cell: (item) => item.patient };
const billed: Column = { head: "Billed", cell: (item) => amount(item.billed), money: true };
const flags: Column = {
  head: "Flags",
  cell: (item) => (
    <span className="font-medium text-pencil">
      {item.flags.map((flag) => FLAGS[flag]).join(", ")}
    </span>
  ),
};
const waiting: Column = {
  head: "Waiting",
  cell: (item) => (
    <span className={item.late ? "font-medium text-pencil" : ""}>
      {duration(secondsSince(item.received_at))}
      {item.late && ", late"}
    </span>
  ),
};

/** What each view shows after the claim id. */
export const COLUMNS: Record<View, Column[]> = {
  open: [
    patient,
    waiting,
    {
      head: "Draft",
      cell: (item) => item.draft_decision && <DecisionMark decision={item.draft_decision} />,
    },
    { head: "To pay", cell: (item) => amount(item.draft_payable), money: true },
    billed,
    flags,
    { head: "Opened by", cell: (item) => <span className="text-sign">{item.reviewer}</span> },
  ],
  processing: [waiting, { head: "Progress", cell: (item) => <ClaimStatus item={item} /> }],
  decided: [
    patient,
    {
      head: "Decision",
      cell: (item) => item.decision && <DecisionMark decision={item.decision} />,
    },
    { head: "Paid", cell: (item) => amount(item.payable), money: true },
    billed,
    { head: "Decided by", cell: (item) => <span className="text-sign">{item.decided_by}</span> },
    { head: "On", cell: (item) => item.decided_at && moment(item.decided_at) },
    { head: "Core system", cell: (item) => <ClaimStatus item={item} /> },
  ],
};
