import { rupees } from "@/lib/format";
import { type Decision, ruleName } from "@/lib/words";
import type { Adjudication } from "../types";
import { ClauseText } from "./ClauseText";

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
      <p className="flex justify-between py-1.5">
        Billed <span className="money">{rupees(billed)}</span>
      </p>
      {deductions.map(({ rule_id, clause_id, amount }) => (
        <details key={`${rule_id} ${clause_id}`} className="group border-t border-rule">
          <summary className="flex list-none justify-between gap-4 py-1.5 hover:bg-shade">
            <span>
              {ruleName(rule_id)}
              {clause_id && (
                <span className="ml-2 text-soft underline decoration-dotted underline-offset-4">
                  clause {clause_id}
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
      <p className="flex justify-between border-t-2 border-ink py-1.5 font-semibold">
        {LAST_LINE[decision]} <span className="money">{rupees(payable)}</span>
      </p>
    </div>
  );
}
