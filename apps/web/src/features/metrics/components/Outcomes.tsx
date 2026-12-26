import { ScaleIcon } from "lucide-react";
import { DecisionIcon } from "@/components/DecisionIcon";
import { Section } from "@/components/Section";
import { sumOfRupees } from "@/lib/format";
import { DECISIONS } from "@/lib/words";
import type { Metrics } from "../api/metrics";
import { Figure } from "./Figure";
import { Tally } from "./Tally";

/** The decisions that stand, and what they come to. */
export function Outcomes({ outcomes }: { outcomes: Metrics["outcomes"] }) {
  const all = outcomes.find(({ decision }) => decision === null);
  return (
    <Section title="What was decided" icon={ScaleIcon} colour="text-blue">
      {all && all.claims > 0 && (
        <Figure value={sumOfRupees(all.payable ?? 0)}>
          to pay, of {sumOfRupees(all.billed)} billed
        </Figure>
      )}
      <Tally
        rows={outcomes.flatMap(({ decision, claims, billed, payable }) =>
          decision === null
            ? []
            : {
                name: DECISIONS[decision],
                icon: <DecisionIcon decision={decision} />,
                detail:
                  payable === null
                    ? `${sumOfRupees(billed)} billed, open until it is settled`
                    : `${sumOfRupees(payable)} of ${sumOfRupees(billed)}`,
                count: claims,
              },
        )}
        empty="No claim has been decided in this time."
      />
    </Section>
  );
}
