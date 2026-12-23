import { rupees } from "@/lib/format";
import type { Decision } from "@/lib/words";
import type { Action } from "./api/decisions";

export const ACTIONS: { action: Action; name: string; look: Decision }[] = [
  { action: "pay", name: "Pay", look: "approve" },
  { action: "reject", name: "Reject", look: "reject" },
  { action: "query", name: "Query", look: "query" },
];

/** What a button does, in full: "Pay ₹83,767". */
export function doIt(action: Action, amount: string): string {
  if (action === "reject") return "Reject the claim";
  if (action === "query") return "Send the query";
  const value = Number(amount.replace(/[₹,\s]/g, ""));
  return value > 0 ? `Pay ${rupees(value)}` : "Pay";
}
