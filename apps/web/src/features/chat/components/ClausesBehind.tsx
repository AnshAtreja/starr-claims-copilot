import { ChevronDownIcon } from "lucide-react";
import { ClauseText } from "@/features/claim/components/ClauseText";
import type { DraftedClaim } from "@/features/claim/types";

interface Props {
  ids: string[];
  claim: DraftedClaim;
}

/** The insurer's own words for the clauses that the working of an answer names. */
export function ClausesBehind({ ids, claim }: Props) {
  return (
    <details className="group/clauses">
      <summary className="flex w-fit list-none items-center gap-1 rounded-md text-muted-foreground hover:text-foreground">
        Read {ids.length === 1 ? "clause" : "clauses"} {ids.join(", ")}
        <ChevronDownIcon
          aria-hidden
          className="size-4 transition-transform group-open/clauses:rotate-180"
        />
      </summary>
      <div className="mt-2 grid gap-2">
        {ids.map((id) => (
          <ClauseText key={id} id={id} text={claim.adjudication?.clauses[id]} />
        ))}
      </div>
    </details>
  );
}
