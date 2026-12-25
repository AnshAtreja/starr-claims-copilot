import { day } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { Bar } from "./Bar";

/** Whether decisions keep up with what comes in. Days on which nothing happened are left out. */
export function Daily({ days }: { days: Metrics["daily"] }) {
  const busy = days.filter(({ received, decided }) => received + decided > 0).reverse();
  if (busy.length === 0)
    return <p className="text-muted-foreground">Nothing was received or decided.</p>;
  const most = Math.max(...busy.flatMap(({ received, decided }) => [received, decided]));
  return (
    <table className="w-full border-collapse text-left">
      <thead className="text-muted-foreground">
        <tr>
          <th className="w-28 py-1 font-medium">Day</th>
          <th className="py-1 font-medium">Received</th>
          <th className="py-1 font-medium">Decided</th>
        </tr>
      </thead>
      <tbody>
        {busy.map(({ day: date, received, decided }) => (
          <tr key={date} className="border-t">
            <th scope="row" className="py-1.5 font-normal whitespace-nowrap">
              {day(date)}
            </th>
            <Count value={received} of={most} colour="bg-input" />
            <Count value={decided} of={most} colour="bg-primary" />
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Count(bar: { value: number; of: number; colour: string }) {
  return (
    <td className="py-1.5">
      <span className="grid items-center gap-x-2 gap-y-1 pr-4 sm:grid-cols-[2.5rem_1fr]">
        <span className="money">{bar.value}</span>
        <Bar {...bar} />
      </span>
    </td>
  );
}
