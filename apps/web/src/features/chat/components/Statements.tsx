import type { DraftedClaim } from "@/features/claim/types";
import type { Quote, Statement } from "../types";
import { wordsOf } from "../words";
import { Proof } from "./Proof";

interface Props {
  id: string;
  claim: DraftedClaim;
  statements: Statement[];
  words: number; // how many are written out by now
}

/** Several statements may rest on one sentence of the working. A line of a page is short, and a link
 * to its place, so that stays under each. */
function isAbove(quote: Quote, above: Statement[]): boolean {
  const quoted = above.flatMap((statement) => statement.quotes);
  return !quote.page && quoted.some((other) => !other.page && other.words === quote.words);
}

/** What code found proven, as far as it is written out, each sentence with its proof. */
export function Statements({ id, claim, statements, words }: Props) {
  const written = statements.map(({ text, quotes }, n) => {
    const before = statements.slice(0, n).reduce((sum, s) => sum + wordsOf(s.text).length, 0);
    const all = wordsOf(text);
    const shown = all.slice(0, Math.max(0, words - before));
    return { text: shown.join(" "), quotes, isWhole: shown.length === all.length };
  });
  if (!written[0]?.text) return null;
  return (
    <ul className="grid gap-4">
      {written.map(
        ({ text, quotes, isWhole }, n) =>
          text && (
            <li key={n} className="grid gap-2">
              <p>{text}</p>
              {isWhole &&
                quotes.map((quote, m) => (
                  <div key={m} className="appear">
                    <Proof
                      id={`quote-${id}-${n}-${m}`}
                      claim={claim}
                      quote={quote}
                      isAbove={isAbove(quote, statements.slice(0, n))}
                    />
                  </div>
                ))}
            </li>
          ),
      )}
    </ul>
  );
}
