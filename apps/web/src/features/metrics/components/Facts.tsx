import type { ReactNode } from "react";
import { duration, rupees, secondsSince } from "@/lib/format";
import type { Metrics } from "../api/metrics";

const time = (seconds: number | null) => (seconds === null ? "Not known yet" : duration(seconds));

export function Facts({ metrics }: { metrics: Metrics }) {
  const { waiting, oldest, late, drafted, turnaround_target_days: allowed } = metrics;
  return (
    <dl className="grid gap-x-6 gap-y-2.5 sm:grid-cols-[14rem_1fr]">
      <Fact name="Waiting now">
        {waiting === 0 ? "None" : `${waiting}`}
        {oldest && `, the oldest for ${duration(secondsSince(oldest))}`}
        {late > 0 && (
          <span className="block font-medium text-pencil">
            {late} for longer than the {allowed} days allowed
          </span>
        )}
      </Fact>
      <Fact name="Officer's time on a claim">{time(metrics.handling_s)}</Fact>
      <Fact name="Copilot's time on a claim">{time(metrics.processing_s)}</Fact>
      <Fact name="Cost of the models per claim">
        {metrics.cost_per_claim_inr === null ? "Not known yet" : rupees(metrics.cost_per_claim_inr)}
      </Fact>
      <Fact name="Drafts with a flag">
        {metrics.flagged} of {drafted}
      </Fact>
      <Fact name="Drafts that are queries">
        {metrics.queries} of {drafted}
      </Fact>
    </dl>
  );
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="contents">
      <dt className="text-soft">{name}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}
