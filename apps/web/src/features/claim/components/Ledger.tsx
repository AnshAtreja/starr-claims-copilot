import { ChevronDownIcon } from "lucide-react";
import { ClauseText } from "@/components/ClauseText";
import { rupees } from "@/lib/format";
import { type Decision, ruleName } from "@/lib/words";
import type { Adjudication } from "../types";

const LAST_LINE: Record<Decision, string> = {
  approve: "To pay",
  partial: "To pay",
  query: "To pay, once settled",
  reject: "Payable if the claim were covered",
};

interface Props {
  adjudication: Adjudication;
  decision: Decision;
}

/** From the amount billed to the amount payable, one rule at a time. */
export function Ledger({ adjudication, decision }: Props) {
  const { billed, payable, deductions, clauses } = adjudication;
  return (
    <div>
      <p className="flex justify-between py-2">
        Billed <span className="money">{rupees(billed)}</span>
      </p>
      {deductions.map(({ rule_id, clause_id, amount }) => (
        <details key={`${rule_id} ${clause_id}`} className="group border-t">
          <summary className="flex list-none justify-between gap-4 py-2 hover:bg-muted">
            <span className="flex flex-wrap items-center gap-x-2">
              {ruleName(rule_id)}
              {clause_id && (
                <span className="flex items-center gap-1 text-muted-foreground">
                  clause {clause_id}
                  <ChevronDownIcon
                    aria-hidden
                    className="size-4 transition-transform group-open:rotate-180"
                  />
                </span>
              )}
            </span>
            <span className="money">−{rupees(amount)}</span>
          </summary>
          {clause_id && (
            <div className="pb-3">
              <ClauseText id={clause_id} text={clauses[clause_id]} />
            </div>
          )}
        </details>
      ))}
      <p className="flex justify-between border-t border-foreground pt-2 font-semibold">
        {LAST_LINE[decision]} <span className="money">{rupees(payable)}</span>
      </p>
    </div>
  );
}
