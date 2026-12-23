interface Props {
  id: string;
  text: string | undefined;
  quote?: string | undefined; // the words a decision rests on
}

/** The policy's own words, with the ones that matter here marked as if with a pen. */
export function ClauseText({ id, text, quote }: Props) {
  if (!text) return <p className="text-soft">Clause {id}</p>;
  const at = quote ? text.toLowerCase().indexOf(quote.toLowerCase()) : -1;
  return (
    <blockquote className="border-l-2 border-edge pl-3">
      <p className="text-small font-medium text-soft">Clause {id} of the policy</p>
      <p className="font-paper text-small">
        {at < 0 || !quote ? (
          text
        ) : (
          <>
            {text.slice(0, at)}
            <mark className="bg-mark px-0.5">{text.slice(at, at + quote.length)}</mark>
            {text.slice(at + quote.length)}
          </>
        )}
      </p>
    </blockquote>
  );
}
