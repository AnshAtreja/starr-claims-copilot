import { rupees } from "@/lib/format";
import type { Action } from "./api/decisions";

export const ACTIONS: { action: Action; name: string }[] = [
  { action: "pay", name: "Pay" },
  { action: "reject", name: "Reject" },
  { action: "query", name: "Query" },
];

/** What a button does, in full: "Pay ₹83,767". */
export function doIt(action: Action, amount: string): string {
  if (action === "reject") return "Reject the claim";
  if (action === "query") return "Send the query";
  const value = Number(amount.replace(/[₹,\s]/g, ""));
  return value > 0 ? `Pay ${rupees(value)}` : "Pay";
}
