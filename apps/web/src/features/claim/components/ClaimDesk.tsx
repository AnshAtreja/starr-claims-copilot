import { ClipboardListIcon, HistoryIcon } from "lucide-react";
import { useState } from "react";
import { flushSync } from "react-dom";
import { Card } from "@/components/ui/card";
import { Tabs, TabsList, TabsPanel, TabsTab } from "@/components/ui/tabs";
import { useDecisionForm } from "@/features/decision/hooks/useDecisionForm";
import { SpotlightProvider } from "../hooks/spotlight";
import type { DraftedClaim } from "../types";
import { ClaimFoot } from "./ClaimFoot";
import { ClaimHeader } from "./ClaimHeader";
import { ClaimWorking } from "./ClaimWorking";
import { DeletedNote } from "./DeletedNote";
import { History } from "./History";
import { PageViewer } from "./PageViewer";

type Tab = "claim" | "history";

/** The papers on the left, the working on the right, and the decision always at hand below it. Where
 * there is no room for both side by side, the papers stay in sight above the working. */
export function ClaimDesk({ claim }: { claim: DraftedClaim }) {
  const [opened, setOpened] = useState<"form" | "chat" | null>(null); // there is no room for both
  const [tab, setTab] = useState<Tab>("claim");
  const form = useDecisionForm(claim, opened === "form", (isOpen) => {
    setOpened(isOpen ? "form" : null);
    if (isOpen) setTab("claim"); // where the flags are that the decision has to answer
  });
  const firstPage = claim.pages.find((page) => page.doc_type === "bill") ?? claim.pages[0];

  // To a value on the claim, which must be on the screen before the page can scroll to it.
  function showClaim() {
    flushSync(() => {
      setTab("claim");
      setOpened((now) => (now === "chat" ? null : now)); // it would lie over the value
    });
  }

  return (
    <SpotlightProvider firstPage={firstPage?.id ?? null}>
      <div className="beside:grid beside:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div
          data-papers
          className="sticky top-(--away) z-10 h-(--papers) border-b bg-background lg:top-[calc(var(--away)+var(--top-bar))] lg:h-[calc(100dvh-var(--away)-var(--top-bar))] beside:border-r beside:border-b-0 beside:max-lg:h-[calc(100dvh-var(--away))]"
        >
          <PageViewer claim={claim} onFind={showClaim} />
        </div>
        <div className="flex flex-col gap-4 p-4 sm:p-6">
          <ClaimHeader claim={claim} />
          <Tabs
            value={tab}
            onValueChange={(next: Tab) => setTab(next)}
            className="flex flex-col gap-4"
          >
            <TabsList aria-label="About this claim">
              <TabsTab value="claim">
                <ClipboardListIcon aria-hidden className="size-4 text-blue" />
                Claim
              </TabsTab>
              <TabsTab value="history">
                <HistoryIcon aria-hidden className="size-4 text-violet" />
                History
              </TabsTab>
            </TabsList>
            {/* What an officer has unfolded or typed there stays while they read the history. */}
            <TabsPanel value="claim" keepMounted className="flex flex-col gap-4">
              <ClaimWorking claim={claim} form={form} />
            </TabsPanel>
            <TabsPanel value="history">
              <History claim={claim} />
            </TabsPanel>
          </Tabs>
          {claim.status === "deleted" ? (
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
