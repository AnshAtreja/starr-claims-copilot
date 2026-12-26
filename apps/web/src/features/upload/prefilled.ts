/** Goes with a link to the form for a new claim, for a claim whose files have to be sent again. Not in
 * the address: that ends up in logs, which must not have a policy number. */
export interface Prefilled {
  claimId: string;
  policyNumber: string;
}

export function readPrefilled(state: unknown): Partial<Prefilled> {
  if (typeof state !== "object" || state === null || !("claimId" in state)) return {};
  const { claimId, policyNumber } = state as Prefilled;
  return { claimId, policyNumber };
}
