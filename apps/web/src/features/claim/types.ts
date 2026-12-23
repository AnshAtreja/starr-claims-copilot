import type { Schemas } from "@/lib/api";

export type Claim = Schemas["ClaimDetail"];
export type Page = Schemas["Page"];
export type Source = Schemas["Source"];
export type ClaimField = Schemas["ClaimField"];
export type Adjudication = Schemas["Adjudication"];
export type Line = Schemas["Line"];
export type Step = Schemas["Step"];
export type FraudSignal = Claim["flags"][number];
export type AuditEntry = Schemas["AuditEntry"];

/** A claim that has been read: there is a draft to decide on. */
export type DraftedClaim = Claim & { draft: NonNullable<Claim["draft"]> };

export function isDrafted(claim: Claim): claim is DraftedClaim {
  return claim.draft !== null;
}

/** A value, and the place on the papers it was read from. `key` is also the id of the element that
 * shows the value, so a click on the paper can lead back to it. */
export interface Spot {
  key: string;
  label: string;
  source: Source;
}
