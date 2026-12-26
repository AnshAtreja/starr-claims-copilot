import { FilePenLineIcon } from "lucide-react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { Section } from "@/components/Section";
import { rupees, sentence } from "@/lib/format";
import type { DraftedClaim } from "../types";
import { Caveats } from "./Caveats";
import { Ledger } from "./Ledger";

/** What the copilot proposes, why, and what the amount is made of. */
export function DraftSummary({ claim }: { claim: DraftedClaim }) {
  const { draft, adjudication } = claim;
  return (
    <Section
      title="The copilot's draft"
      icon={FilePenLineIcon}
      colour="text-violet"
      hint={
        <p>
          A proposal. The policy&apos;s rules worked out the amount, and an AI model did not.
          Nothing goes to the core system until an officer has decided.
        </p>
      }
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="money text-5xl font-semibold">{rupees(draft.payable)}</p>
        <div>
          <DecisionBadge decision={draft.decision} isDraft />
          {adjudication && (
            <p className="mt-1 text-muted-foreground">of {rupees(adjudication.billed)} billed</p>
          )}
        </div>
      </div>
      <ul className="grid gap-1">
        {draft.reasons.map((reason) => (
          <li key={reason}>{sentence(reason)}</li>
        ))}
      </ul>
      <Caveats claim={claim} />
      {adjudication ? (
        <Ledger adjudication={adjudication} decision={draft.decision} />
      ) : (
        <p>
          No amount was worked out, because no policy wording fits this claim&apos;s plan and date.
        </p>
      )}
    </Section>
  );
}
