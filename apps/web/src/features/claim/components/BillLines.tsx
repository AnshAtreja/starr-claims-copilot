import { rupees, sentence } from "@/lib/format";
import type { Adjudication } from "../types";
import { BillLine } from "./BillLine";
import { Section } from "./Section";

/** Every line of the bill, and below it what was then done to their sum. */
export function BillLines({ adjudication }: { adjudication: Adjudication }) {
  const { lines, steps, clauses, billed } = adjudication;
  return (
    <Section title="The bill, line by line">
      <table className="w-full border-collapse text-left">
        <thead className="text-small text-soft">
          <tr>
            <th className="py-1 font-medium">Line</th>
            <th className="py-1 pl-4 text-right font-medium">Billed</th>
            <th className="py-1 pl-4 text-right font-medium">Payable</th>
          </tr>
        </thead>
        {lines.map((line) => (
          <BillLine key={line.position} line={line} clauses={clauses} />
        ))}
        <tfoot className="border-t-2 border-ink">
          {steps.map(({ rule_id, clause_id, note, after }, index) => (
            <tr key={rule_id} className="border-b border-rule align-top last:border-0">
              <th scope="row" className="py-2 font-normal">
                {sentence(note)}
                {clause_id && ` (clause ${clause_id})`}
              </th>
              <td className="money py-2 pl-4 text-right">{index === 0 && rupees(billed)}</td>
              <td className="money py-2 pl-4 text-right font-semibold">{rupees(after)}</td>
            </tr>
          ))}
        </tfoot>
      </table>
    </Section>
  );
}
