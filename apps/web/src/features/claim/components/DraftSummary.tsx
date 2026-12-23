import { DecisionMark } from "@/components/ui/DecisionMark";
import { rupees, sentence } from "@/lib/format";
import type { DraftedClaim } from "../types";
import { Ledger } from "./Ledger";
import { Section } from "./Section";

/** What the copilot proposes, why, and what the amount is made of. */
export function DraftSummary({ claim }: { claim: DraftedClaim }) {
  const { draft, adjudication } = claim;
  return (
    <Section title="The copilot's draft">
      <div className="flex flex-wrap items-end gap-x-5 gap-y-1">
        <p className="money text-figure font-semibold">{rupees(draft.payable)}</p>
        <div className="pb-0.5 text-lead">
          <DecisionMark decision={draft.decision} />
          {adjudication && <p className="text-soft">of {rupees(adjudication.billed)} billed</p>}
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

/** What the copilot could not verify or had to choose. It stands next to the amount on purpose. */
function Caveats({ claim }: { claim: DraftedClaim }) {
  const findings = claim.adjudication?.findings ?? [];
  const notes = [
    ...findings.filter(({ kind }) => kind !== "reject").map(({ text }) => text),
    ...(claim.adjudication?.member.notes ?? []),
  ];
  if (notes.length === 0) return null;
  return (
    <div className="border-l-4 border-query bg-shade px-4 py-3">
      <h3 className="font-semibold">Keep in mind</h3>
      <ul className="grid gap-1">
        {[...new Set(notes)].map((note) => (
          <li key={note}>{sentence(note)}</li>
        ))}
      </ul>
    </div>
  );
}
