import { ReceiptTextIcon } from "lucide-react";
import { Section } from "@/components/Section";
import { rupees, sentence } from "@/lib/format";
import type { Adjudication } from "../types";
import { BillLine } from "./BillLine";

/** Every line of the bill, and below it what was then done to their sum. */
export function BillLines({ adjudication }: { adjudication: Adjudication }) {
  const { lines, steps, clauses, billed } = adjudication;
  return (
    <Section
      title="The bill, line by line"
      icon={ReceiptTextIcon}
      colour="text-green"
      hint={
        <p>
          Press a line to see where it stands on the bill, how its amount came about, and the words
          of the policy behind it.
        </p>
      }
    >
      <table className="w-full border-collapse text-left">
        <thead className="text-muted-foreground">
          <tr>
            <th className="w-full py-1 font-medium">Line</th>
            <th className="py-1 pl-4 text-right font-medium">Billed</th>
            <th className="py-1 pl-4 text-right font-medium">Payable</th>
          </tr>
        </thead>
        {lines.map((line) => (
          <BillLine key={line.position} line={line} clauses={clauses} />
        ))}
        <tfoot className="border-t border-foreground">
          {steps.map(({ rule_id, clause_id, note, after }, index) => (
            <tr key={rule_id} className="border-b align-top last:border-0">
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
