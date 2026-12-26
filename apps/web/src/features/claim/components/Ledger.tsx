import { ClauseText } from "@/components/ClauseText";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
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
      {deductions.map(({ rule_id, clause_id, amount }) =>
        clause_id ? (
          <Collapsible key={`${rule_id} ${clause_id}`} className="border-t">
            <CollapsibleTrigger className="flex w-full justify-between gap-4 py-2 hover:bg-muted">
              <span className="flex flex-wrap items-center gap-x-2">
                {ruleName(rule_id)}
                <span className="flex items-center gap-1 text-muted-foreground">
                  clause {clause_id}
                  <CollapsibleChevron />
                </span>
              </span>
              <span className="money">−{rupees(amount)}</span>
            </CollapsibleTrigger>
            <CollapsiblePanel hiddenUntilFound>
              <div className="pb-3">
                <ClauseText id={clause_id} text={clauses[clause_id]} />
              </div>
            </CollapsiblePanel>
          </Collapsible>
        ) : (
          <p key={rule_id} className="flex justify-between gap-4 border-t py-2">
            {ruleName(rule_id)} <span className="money">−{rupees(amount)}</span>
          </p>
        ),
      )}
      <p className="flex justify-between border-t border-foreground pt-2 font-semibold">
        {LAST_LINE[decision]} <span className="money">{rupees(payable)}</span>
      </p>
    </div>
  );
}
