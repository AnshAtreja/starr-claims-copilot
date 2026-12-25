import { ClauseText } from "@/components/ClauseText";
import { fromCode, rupees, sentence } from "@/lib/format";
import { ruleName } from "@/lib/words";
import type { Line } from "../types";

interface Props {
  line: Line;
  clauses: Readonly<Record<string, string>>;
}

/** How a line's amount came about: each rule, what it did, and the clauses it all follows from. */
export function Working({ line, clauses }: Props) {
  const { citation, steps, category, category_source } = line;
  const cited = new Set([citation?.clause_id, ...steps.map((step) => step.clause_id)]);
  return (
    <div className="grid gap-3 rounded-lg bg-muted p-4">
      <p>
        {category
          ? `Counted as ${fromCode(category).toLowerCase()} (${category_source}).`
          : sentence(line.note)}
      </p>
      {steps.length > 0 && (
        <ol className="grid gap-1">
          {steps.map((step) => (
            <li key={step.rule_id} className="flex justify-between gap-6">
              <span>
                {ruleName(step.rule_id)}
                <span className="block text-muted-foreground">{sentence(step.note)}</span>
              </span>
              <span className="money text-right">
                {rupees(step.before)}
                <span className="block font-medium">{rupees(step.after)}</span>
              </span>
            </li>
          ))}
        </ol>
      )}
      {[...cited].map(
        (id) =>
          id && (
            <ClauseText
              key={id}
              id={id}
              text={clauses[id]}
              quote={id === citation?.clause_id ? citation.quote : undefined}
            />
          ),
      )}
    </div>
  );
}
