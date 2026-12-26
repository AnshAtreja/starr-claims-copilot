import { rupees } from "@/lib/format";
import type { Decision } from "@/lib/words";
import type { Action } from "./api/decisions";

interface Choosable {
  action: Action;
  name: string;
  look: Decision;
  means: string;
}

export const ACTIONS: Choosable[] = [
  {
    action: "pay",
    name: "Pay",
    look: "approve",
    means: "the claim is approved, in full or in part, with the amount you enter.",
  },
  { action: "reject", name: "Reject", look: "reject", means: "nothing is paid." },
  {
    action: "query",
    name: "Query",
    look: "query",
    means: "something has to be cleared up first, so nothing is paid yet.",
  },
];

/** What a button does, in full: "Pay ₹83,767". */
export function doIt(action: Action, amount: string): string {
  if (action === "reject") return "Reject the claim";
  if (action === "query") return "Send the query";
  const value = Number(amount.replace(/[₹,\s]/g, ""));
  return value > 0 ? `Pay ${rupees(value)}` : "Pay";
}
