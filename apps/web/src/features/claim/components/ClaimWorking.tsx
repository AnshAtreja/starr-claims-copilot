import type { DecisionForm } from "@/features/decision/hooks/useDecisionForm";
import type { DraftedClaim } from "../types";
import { BillLines } from "./BillLines";
import { ClaimDetails } from "./ClaimDetails";
import { ClauseAnswers } from "./ClauseAnswers";
import { DraftSummary } from "./DraftSummary";
import { FlagsPanel } from "./FlagsPanel";
import { HospitalNetwork } from "./HospitalNetwork";

/** What the decision rests on: the draft, the flags, and how each amount came about. */
export function ClaimWorking({ claim, form }: { claim: DraftedClaim; form: DecisionForm }) {
  const isDeleted = claim.status === "deleted";
  // A question to the officer comes before the amount that rests on it.
  const isAsking = claim.network === null && !claim.decision && !isDeleted;
  return (
    <>
      {isAsking && <HospitalNetwork claim={claim} />}
      <DraftSummary claim={claim} />
      {!isAsking && <HospitalNetwork claim={claim} />}
      <FlagsPanel
        signals={claim.flags}
        checked={form.checkedFlags}
        onCheck={isDeleted || (claim.decision && !form.isOpen) ? null : form.checkFlag}
        isRefused={Boolean(form.error?.fields.checked_flags)}
      />
      {claim.adjudication && <BillLines adjudication={claim.adjudication} />}
      {claim.adjudication && <ClauseAnswers adjudication={claim.adjudication} />}
      <ClaimDetails fields={claim.fields} />
    </>
  );
}
