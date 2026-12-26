import { useState } from "react";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { count } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { inWeeks, period, type Slot, slotsOf } from "../period";
import { Columns } from "./Columns";

/** Whether decisions keep up with what comes in. */
export function Daily({ days }: { days: Metrics["daily"] }) {
  const [pointed, setPointed] = useState<number | null>(null);
  const slots = slotsOf(days);
  const busy = slots.filter(({ received, decided }) => received + decided > 0);
  if (busy.length === 0)
    return <p className="text-muted-foreground">Nothing was received or decided.</p>;
  const most = Math.max(...busy.flatMap(({ received, decided }) => [received, decided]));
  const total = (what: "received" | "decided") => slots.reduce((sum, slot) => sum + slot[what], 0);
  const shown = (pointed !== null && slots[pointed]) || {
    name: `In ${period(days.length)}`,
    received: total("received"),
    decided: total("decided"),
  };
  return (
    <>
      <p>
        <span className="font-medium">{shown.name}:</span> {count(shown.received)} received,{" "}
        {count(shown.decided)} decided
      </p>
      <div aria-hidden className="relative" onMouseLeave={() => setPointed(null)}>
        <div className="absolute inset-0 flex">
          {slots.map(({ name }, index) => (
            <span
              key={name}
              aria-hidden
              data-testid="slot"
              onMouseEnter={() => setPointed(index)}
              className={`flex-1 ${index === pointed ? "bg-accent" : ""}`}
            />
          ))}
        </div>
        <Columns name="Received" values={slots.map((slot) => slot.received)} most={most} />
        <Columns name="Decided" values={slots.map((slot) => slot.decided)} most={most} />
        <p className="pointer-events-none relative flex justify-between pt-1 text-muted-foreground">
          <span>{slots[0]?.name}</span>
          <span>{inWeeks(days.length) ? "This week" : "Today"}</span>
        </p>
      </div>
      <Numbers slots={busy} />
    </>
  );
}

/** The same as a table, for whoever cannot see or point at the chart. */
function Numbers({ slots }: { slots: Slot[] }) {
  return (
    <Collapsible>
      <CollapsibleTrigger className="flex w-fit items-center gap-1 py-1 text-muted-foreground hover:text-foreground">
        As a table
        <CollapsibleChevron />
      </CollapsibleTrigger>
      <CollapsiblePanel hiddenUntilFound>
        <table className="mt-2 w-full max-w-md border-collapse">
          <thead className="text-muted-foreground">
            <tr>
              <th className="py-1 text-left font-medium">When</th>
              <th className="py-1 text-right font-medium">Received</th>
              <th className="py-1 text-right font-medium">Decided</th>
            </tr>
          </thead>
          <tbody>
            {slots.toReversed().map(({ name, received, decided }) => (
              <tr key={name} className="border-t">
                <th scope="row" className="py-1.5 text-left font-normal">
                  {name}
                </th>
                <td className="money text-right">{count(received)}</td>
                <td className="money text-right">{count(decided)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CollapsiblePanel>
    </Collapsible>
  );
}
