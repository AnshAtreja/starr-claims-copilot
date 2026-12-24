import { FilePenLineIcon, InfoIcon } from "lucide-react";
import { DecisionBadge } from "@/components/DecisionBadge";
import { IconText } from "@/components/IconText";
import { Section } from "@/components/Section";
import { rupees, sentence } from "@/lib/format";
import type { DraftedClaim } from "../types";
import { Ledger } from "./Ledger";

/** What the copilot proposes, why, and what the amount is made of. */
export function DraftSummary({ claim }: { claim: DraftedClaim }) {
  const { draft, adjudication } = claim;
  return (
    <Section title="The copilot's draft" icon={FilePenLineIcon} colour="text-violet">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="money text-5xl font-semibold">{rupees(draft.payable)}</p>
        <div>
          <DecisionBadge decision={draft.decision} />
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

/** What the copilot could not verify or had to choose, unless the draft's reasons say it already. It
 * stands next to the amount on purpose. */
function Caveats({ claim }: { claim: DraftedClaim }) {
  const findings = claim.adjudication?.findings.map(({ text }) => text) ?? [];
  const isSaid = (text: string) => claim.draft.reasons.some((reason) => reason.startsWith(text));
  const notes = [
    ...findings.filter((text) => !isSaid(text)),
    ...(claim.adjudication?.member.notes ?? []),
    ...claim.pages.flatMap((page) => page.notes),
  ];
  if (notes.length === 0) return null;
  return (
    <div className="rounded-lg bg-muted p-4">
      <h3 className="font-semibold">
        <IconText icon={InfoIcon} colour="text-blue">
          Keep in mind
        </IconText>
      </h3>
      <ul className="mt-1 grid gap-1 wrap-anywhere">
        {[...new Set(notes)].map((note) => (
          <li key={note}>{sentence(note)}</li>
        ))}
      </ul>
    </div>
  );
}
