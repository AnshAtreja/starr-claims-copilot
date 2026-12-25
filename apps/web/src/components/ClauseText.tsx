import { clauseName } from "@/lib/words";

interface Props {
  id: string;
  text: string | undefined;
  quote?: string | undefined; // the words a decision rests on
}

/** The insurer's own words, with the ones that matter here marked as if with a pen. */
export function ClauseText({ id, text, quote }: Props) {
  if (!text) return <p className="text-muted-foreground">Clause {id}</p>;
  const at = quote ? text.toLowerCase().indexOf(quote.toLowerCase()) : -1;
  return (
    <blockquote className="border-l-2 border-input pl-3">
      <p className="font-medium text-muted-foreground">{clauseName(id)}</p>
      <p className="font-paper text-sm">
        {at < 0 || !quote ? (
          text
        ) : (
          <>
            {text.slice(0, at)}
            <mark className="rounded-sm bg-mark box-decoration-clone px-0.5 text-ink">
              {text.slice(at, at + quote.length)}
            </mark>
            {text.slice(at + quote.length)}
          </>
        )}
      </p>
    </blockquote>
  );
}
