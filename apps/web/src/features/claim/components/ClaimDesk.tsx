import { ClaimChat } from "@/features/chat/components/ClaimChat";
import { DecisionBar } from "@/features/decision/components/DecisionBar";
import { useDecisionForm } from "@/features/decision/hooks/useDecisionForm";
import { SpotlightProvider } from "../hooks/spotlight";
import type { DraftedClaim } from "../types";
import { BillLines } from "./BillLines";
import { ClaimDetails } from "./ClaimDetails";
import { ClaimHeader } from "./ClaimHeader";
import { ClauseAnswers } from "./ClauseAnswers";
import { DraftSummary } from "./DraftSummary";
import { FlagsPanel } from "./FlagsPanel";
import { History } from "./History";
import { HospitalNetwork } from "./HospitalNetwork";
import { PageViewer } from "./PageViewer";

/** The papers on the left, the working on the right, and the decision always at hand below it. Where
 * there is no room for both side by side, the papers stay in sight above the working. */
export function ClaimDesk({ claim }: { claim: DraftedClaim }) {
  const form = useDecisionForm(claim);
  const firstPage = claim.pages.find((page) => page.doc_type === "bill") ?? claim.pages[0];
  // A question to the officer comes before the amount that rests on it.
  const isAsking = claim.network === null && !claim.decision;
  return (
    <SpotlightProvider firstPage={firstPage?.id ?? null}>
      <div className="beside:grid beside:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div
          data-papers
          className="sticky top-0 z-10 h-(--papers) border-b bg-background lg:top-(--top-bar) lg:h-[calc(100dvh-var(--top-bar))] beside:border-r beside:border-b-0 beside:max-lg:h-dvh"
        >
          <PageViewer claim={claim} />
        </div>
        <div className="flex flex-col gap-4 p-4 sm:p-6">
          <ClaimHeader claim={claim} />
          {isAsking && <HospitalNetwork claim={claim} />}
          <DraftSummary claim={claim} />
          {!isAsking && <HospitalNetwork claim={claim} />}
          <FlagsPanel
            signals={claim.flags}
            checked={form.checkedFlags}
            onCheck={claim.decision && !form.isOpen ? null : form.checkFlag}
            isRefused={Boolean(form.error?.fields.checked_flags)}
          />
          {claim.adjudication && <BillLines adjudication={claim.adjudication} />}
          {claim.adjudication && <ClauseAnswers adjudication={claim.adjudication} />}
          <ClaimDetails fields={claim.fields} />
          <ClaimChat claim={claim} />
          <History claim={claim} />
          <DecisionBar claim={claim} form={form} />
        </div>
      </div>
    </SpotlightProvider>
  );
}
