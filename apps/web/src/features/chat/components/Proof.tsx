import { EyeIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { ClauseText } from "@/features/claim/components/ClauseText";
import { SourceLink } from "@/features/claim/components/SourceLink";
import { nameOf } from "@/features/claim/pages";
import type { DraftedClaim } from "@/features/claim/types";
import { sentence } from "@/lib/format";
import type { Quote } from "../types";

interface Props {
  id: string;
  claim: DraftedClaim;
  quote: Quote;
  isAbove: boolean; // these words already stand under an earlier statement
}

const WORKING = "How the draft was worked out";

/** The words a statement rests on: on a page, in a clause, or in the working of the draft. */
export function Proof({ id, claim, quote, isAbove }: Props) {
  const { words, page, clause_id, compare } = quote;
  if (isAbove)
    return (
      <p className="border-l-2 border-input pl-3 text-muted-foreground">
        {clause_id ? `Clause ${clause_id}` : WORKING}, as quoted above
      </p>
    );
  if (clause_id)
    return (
      <ClauseText id={clause_id} text={claim.adjudication?.clauses[clause_id]} quote={words} />
    );
  const paper = claim.pages.find(({ id: pageId }) => pageId === page?.page_id);
  const from = paper ? nameOf(paper, claim.pages) : WORKING;
  return (
    <blockquote className="border-l-2 border-input pl-3">
      <p className="font-medium text-muted-foreground">{from}</p>
      {page ? (
        <SourceLink id={id} label={from} source={page}>
          {words}
        </SourceLink>
      ) : (
        <p>{sentence(words)}</p>
      )}
      {compare && (
        <p>
          <IconText icon={EyeIcon} colour="text-amber">
            A second reading did not confirm this. Compare it with the page.
          </IconText>
        </p>
      )}
    </blockquote>
  );
}
