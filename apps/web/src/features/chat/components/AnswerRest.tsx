import { CircleAlertIcon, type LucideIcon, SearchXIcon, StampIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { SourceLink } from "@/features/claim/components/SourceLink";
import { nameOf } from "@/features/claim/pages";
import type { DraftedClaim } from "@/features/claim/types";
import type { Answer, OpenPart } from "../types";
import { whatIsMissing, whatIsOpen } from "../words";
import { ClausesBehind } from "./ClausesBehind";

interface Props {
  id: string;
  claim: DraftedClaim;
  answer: Answer;
}

interface Look {
  icon: LucideIcon;
  colour: string;
}
const WHY: Record<OpenPart["why"], Look> = {
  not_found: { icon: SearchXIcon, colour: "text-amber" },
  declined: { icon: StampIcon, colour: "text-violet" },
};
const LOOKS: Partial<Record<Answer["verdict"], Look>> = WHY;
const INCOMPLETE = { icon: CircleAlertIcon, colour: "text-amber" };

/** Below the sentences of an answer: the clauses behind it, what is missing, and where to look. */
export function AnswerRest({ id, claim, answer }: Props) {
  const missing = whatIsMissing(answer);
  const pages = claim.pages.filter((page) => answer.look_at.includes(page.id));
  return (
    <>
      {answer.clauses.length > 0 && <ClausesBehind ids={answer.clauses} claim={claim} />}
      {answer.leaves.map((part) => (
        <p key={`${part.why} ${part.words}`}>
          <IconText {...WHY[part.why]}>{whatIsOpen(part)}</IconText>
        </p>
      ))}
      {missing && (
        <p>
          <IconText {...(LOOKS[answer.verdict] ?? INCOMPLETE)}>{missing}</IconText>
        </p>
      )}
      {pages.length > 0 && (
        <p>
          Look for yourself:{" "}
          {pages.map((page, n) => (
            <span key={page.id}>
              {n > 0 && ", "}
              <SourceLink
                id={`look-${id}-${n}`}
                label={nameOf(page, claim.pages)}
                source={{ page_id: page.id, box: null }}
              >
                {nameOf(page, claim.pages)}
              </SourceLink>
            </span>
          ))}
        </p>
      )}
    </>
  );
}
