import { CircleAlertIcon, type LucideIcon, SearchXIcon, StampIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { SourceLink } from "@/features/claim/components/SourceLink";
import { nameOf } from "@/features/claim/pages";
import type { DraftedClaim } from "@/features/claim/types";
import { sentence } from "@/lib/format";
import type { Answer, Quote, Statement } from "../types";
import { whatIsMissing } from "../words";
import { ClausesBehind } from "./ClausesBehind";
import { Proof } from "./Proof";

interface Props {
  id: string;
  claim: DraftedClaim;
  answer: Answer;
}

const LOOKS: Partial<Record<Answer["verdict"], { icon: LucideIcon; colour: string }>> = {
  not_found: { icon: SearchXIcon, colour: "text-amber" },
  declined: { icon: StampIcon, colour: "text-violet" },
};
const INCOMPLETE = { icon: CircleAlertIcon, colour: "text-amber" };

/** Several statements may rest on one sentence of the working. A line of a page is short, and a link
 * to its place, so that stays under each. */
function isAbove(quote: Quote, above: Statement[]): boolean {
  const quoted = above.flatMap((statement) => statement.quotes);
  return !quote.page && quoted.some((other) => !other.page && other.words === quote.words);
}

/** What code found proven, each statement with its proof, and then what is missing. */
export function AnswerText({ id, claim, answer }: Props) {
  const missing = whatIsMissing(answer);
  const pages = claim.pages.filter((page) => answer.look_at.includes(page.id));
  return (
    <>
      {answer.statements.length > 0 && (
        <ul className="grid gap-4">
          {answer.statements.map(({ text, quotes }, n) => (
            <li key={n} className="grid gap-2">
              <p>{sentence(text)}</p>
              {quotes.map((quote, m) => (
                <Proof
                  key={m}
                  id={`quote-${id}-${n}-${m}`}
                  claim={claim}
                  quote={quote}
                  isAbove={isAbove(quote, answer.statements.slice(0, n))}
                />
              ))}
            </li>
          ))}
        </ul>
      )}
      {answer.clauses.length > 0 && <ClausesBehind ids={answer.clauses} claim={claim} />}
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
