/** The words for the codes the server uses. A code without words of its own still reads well. */
import type { Schemas } from "./api";
import { fromCode } from "./format";

export type Decision = Schemas["Decision"];
export type Flag = Schemas["FraudFlag"];
export type ClaimKind = Schemas["ClaimType"];

export const DECISIONS: Record<Decision, string> = {
  approve: "Approved",
  partial: "Partly approved",
  reject: "Rejected",
  query: "Query raised",
};

export const CLAIM_TYPES: Record<ClaimKind, string> = {
  inpatient: "Inpatient",
  daycare: "Day care",
};

export const FLAGS: Record<Flag, string> = {
  duplicate_bill: "Duplicate bill",
  impossible_dates: "Impossible dates",
  total_mismatch: "Total does not match",
  name_age_mismatch: "Name or age differs",
};

/** What each check looks for. */
export const FLAG_MEANINGS: Record<Flag, string> = {
  duplicate_bill: "Another claim came in with this bill before.",
  impossible_dates: "The discharge or the bill is dated before the admission.",
  total_mismatch: "The total on the bill is not the sum of its lines.",
  name_age_mismatch: "The papers do not seem to be about one and the same person.",
};

export const REASON_CODES: Record<Schemas["ReasonCode"], string> = {
  misread: "A document was misread",
  wrong_rule: "A policy rule was applied wrongly",
  doubt_cleared: "Checked, and the documents are genuine",
  doubt_confirmed: "Checked, and the documents are not genuine",
  new_information: "The hospital or the member told us more",
  exception: "An exception to the policy",
  other: "Something else",
};

const PAGES: Partial<Record<Schemas["DocType"], string>> = { id_card: "ID card" };

export function pageName(type: Schemas["DocType"] | null): string {
  return type ? (PAGES[type] ?? fromCode(type)) : "Page";
}

const RULES: Partial<Record<string, string>> = {
  ROOM_RENT_LIMIT: "Room rent above the daily limit",
  ROOM_RENT_PROPORTIONATE: "Charges reduced with the room rent",
  NON_PAYABLE_ITEMS: "Items the policy does not pay for",
  SUB_LIMIT: "Above the limit for this treatment",
  SUM_INSURED_CAP: "Above the sum insured",
  CO_PAY: "Co-pay",
  NON_NETWORK_CO_PAY: "Co-pay outside the network",
  LINE_TOTAL: "Total of the lines",
};

export function ruleName(ruleId: string): string {
  return RULES[ruleId] ?? fromCode(ruleId);
}

/** Where a clause stands: in the policy, or in a change request that no policy document has yet. */
export function clauseName(id: string): string {
  return id.startsWith("CR-") ? `Clause ${id}, a change request` : `Clause ${id} of the policy`;
}
