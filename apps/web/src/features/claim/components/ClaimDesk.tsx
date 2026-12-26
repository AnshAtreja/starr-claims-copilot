import { useState } from "react";
import { Card } from "@/components/ui/card";
import { useDecisionForm } from "@/features/decision/hooks/useDecisionForm";
import { SpotlightProvider } from "../hooks/spotlight";
import type { DraftedClaim } from "../types";
import { BillLines } from "./BillLines";
import { ClaimDetails } from "./ClaimDetails";
import { ClaimFoot } from "./ClaimFoot";
import { ClaimHeader } from "./ClaimHeader";
import { ClauseAnswers } from "./ClauseAnswers";
import { DeletedNote } from "./DeletedNote";
import { DraftSummary } from "./DraftSummary";
import { FlagsPanel } from "./FlagsPanel";
import { History } from "./History";
import { HospitalNetwork } from "./HospitalNetwork";
import { PageViewer } from "./PageViewer";

/** The papers on the left, the working on the right, and the decision always at hand below it. Where
 * there is no room for both side by side, the papers stay in sight above the working. */
export function ClaimDesk({ claim }: { claim: DraftedClaim }) {
  const [opened, setOpened] = useState<"form" | "chat" | null>(null); // there is no room for both
  const form = useDecisionForm(claim, opened === "form", (isOpen) =>
    setOpened(isOpen ? "form" : null),
  );
  const firstPage = claim.pages.find((page) => page.doc_type === "bill") ?? claim.pages[0];
  // A question to the officer comes before the amount that rests on it.
  const isDeleted = claim.status === "deleted";
  const isAsking = claim.network === null && !claim.decision && !isDeleted;
  return (
    <SpotlightProvider firstPage={firstPage?.id ?? null}>
      <div className="beside:grid beside:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div
          data-papers
          className="sticky top-(--away) z-10 h-(--papers) border-b bg-background lg:top-[calc(var(--away)+var(--top-bar))] lg:h-[calc(100dvh-var(--away)-var(--top-bar))] beside:border-r beside:border-b-0 beside:max-lg:h-[calc(100dvh-var(--away))]"
        >
          <PageViewer
            claim={claim}
            // The value is in the working, which must not be under the chat.
            onFind={() => setOpened((now) => (now === "chat" ? null : now))}
          />
        </div>
        <div className="flex flex-col gap-4 p-4 sm:p-6">
          <ClaimHeader claim={claim} />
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
          <History claim={claim} />
          {isDeleted ? (
            <Card className="sticky bottom-4 z-10 mt-auto bg-popover p-4 shadow-lg">
              <DeletedNote claimId={claim.id} />
            </Card>
          ) : (
            <ClaimFoot
              claim={claim}
              form={form}
              isChatOpen={opened === "chat"}
              onChat={(isOpen) => {
                form.close();
                setOpened(isOpen ? "chat" : null);
              }}
            />
          )}
        </div>
      </div>
    </SpotlightProvider>
  );
}
