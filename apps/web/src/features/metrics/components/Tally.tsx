import type { ReactNode } from "react";
import { count as written } from "@/lib/format";
import { Bar } from "./Bar";

interface Row {
  name: string;
  icon?: ReactNode;
  detail?: string;
  count: number;
}

/** Named counts, with bars that compare them. */
export function Tally({ rows, empty }: { rows: Row[]; empty?: string }) {
  if (rows.length === 0) return empty && <p className="text-muted-foreground">{empty}</p>;
  const most = Math.max(1, ...rows.map(({ count }) => count));
  return (
    <dl className="grid grid-cols-[1fr_7rem] gap-x-3 gap-y-2.5 sm:grid-cols-[1fr_9rem]">
      {rows.map(({ name, icon, detail, count }) => (
        <div key={name} className="contents">
          <dt>
            <span className="flex items-center gap-1.5">
              {icon} {name}
            </span>
            {detail && <span className="text-muted-foreground">{detail}</span>}
          </dt>
          <dd className="grid h-lh grid-cols-[1fr_auto] items-center gap-3">
            <Bar value={count} of={most} />
            <span className="money col-start-2 min-w-10 text-right font-medium">
              {written(count)}
            </span>
          </dd>
        </div>
      ))}
    </dl>
  );
}
