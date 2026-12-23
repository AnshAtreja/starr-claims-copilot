import { duration } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { Bar } from "./Bar";

const DAY_S = 86_400;

/** The number the pilot is about: from receiving a claim to deciding it. */
export function Turnaround({ metrics }: { metrics: Metrics }) {
  const { turnaround_s, slowest_s, turnaround_target_days: allowed } = metrics;
  if (turnaround_s === null || slowest_s === null) {
    return <p className="text-lead">No claim has been decided in this time.</p>;
  }
  const inTime = turnaround_s <= allowed * DAY_S;
  return (
    <section aria-label="Turnaround" className="grid gap-2">
      <p>
        <span className="block text-figure font-semibold">{duration(turnaround_s)}</span>
        <span className="text-lead">from receiving a claim to deciding it</span>
      </p>
      <div className="bg-rule">
        <Bar value={turnaround_s} of={allowed * DAY_S} colour={inTime ? "bg-sign" : "bg-pencil"} />
      </div>
      <p className="text-soft">
        {inTime ? "Within" : "Over"} the {allowed} days allowed. This is the median; nine in ten
        claims were decided within {duration(slowest_s)}.
      </p>
    </section>
  );
}
