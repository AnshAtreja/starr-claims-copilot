import { ClauseText } from "@/components/ClauseText";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { DraftedClaim } from "@/features/claim/types";

interface Props {
  ids: string[];
  claim: DraftedClaim;
}

/** The insurer's own words for the clauses that the working of an answer names. */
export function ClausesBehind({ ids, claim }: Props) {
  return (
    <Collapsible>
      <CollapsibleTrigger className="flex w-fit items-center gap-1 rounded-md text-muted-foreground hover:text-foreground">
        Read {ids.length === 1 ? "clause" : "clauses"} {ids.join(", ")}
        <CollapsibleChevron />
      </CollapsibleTrigger>
      <CollapsiblePanel hiddenUntilFound>
        <div className="grid gap-2 pt-2">
          {ids.map((id) => (
            <ClauseText key={id} id={id} text={claim.adjudication?.clauses[id]} />
          ))}
        </div>
      </CollapsiblePanel>
    </Collapsible>
  );
}
