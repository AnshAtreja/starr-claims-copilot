import { TriangleAlertIcon } from "lucide-react";
import { AboutFlags } from "@/components/AboutFlags";
import { Section } from "@/components/Section";
import { count } from "@/lib/format";
import { FLAGS } from "@/lib/words";
import type { Metrics } from "../api/metrics";
import { Tally } from "./Tally";

/** What the fraud checks raised, and what became of those claims: a flag that never leads to a
 * rejection may be a false alarm. */
export function Flags({ metrics }: { metrics: Metrics }) {
  return (
    <Section title="Flags" icon={TriangleAlertIcon} colour="text-amber" hint={<AboutFlags />}>
      <p>
        {count(metrics.flagged)} of {count(metrics.drafted)} drafts have a flag.
      </p>
      <Tally
        rows={metrics.flags.map(({ code, claims, rejected, paid, open }) => ({
          name: FLAGS[code],
          detail: [
            rejected > 0 && `${count(rejected)} rejected`,
            paid > 0 && `${count(paid)} paid`,
            open > 0 && `${count(open)} open`,
          ]
            .filter(Boolean)
            .join(", "),
          count: claims,
        }))}
      />
    </Section>
  );
}
