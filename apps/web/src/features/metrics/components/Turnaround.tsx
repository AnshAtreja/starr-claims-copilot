import { CircleAlertIcon, CircleCheckIcon, TimerIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { Section } from "@/components/Section";
import { duration } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { Bar } from "./Bar";

const DAY_S = 86_400;

/** The number the pilot is about: from receiving a claim to deciding it. */
export function Turnaround({ metrics }: { metrics: Metrics }) {
  return (
    <Section title="Turnaround" icon={TimerIcon} colour="text-blue">
      <Median metrics={metrics} />
    </Section>
  );
}

function Median({ metrics }: { metrics: Metrics }) {
  const { turnaround_s, slowest_s, turnaround_target_days: allowed } = metrics;
  if (turnaround_s === null || slowest_s === null) {
    return <p>No claim has been decided in this time.</p>;
  }
  const inTime = turnaround_s <= allowed * DAY_S;
  return (
    <>
      <p>
        <span className="block text-5xl font-semibold">{duration(turnaround_s)}</span>
        from receiving a claim to deciding it
      </p>
      <div className="overflow-hidden rounded-[4px] bg-secondary">
        <Bar value={turnaround_s} of={allowed * DAY_S} />
      </div>
      <p>
        <IconText
          icon={inTime ? CircleCheckIcon : CircleAlertIcon}
          colour={inTime ? "text-green" : "text-red"}
        >
          {inTime ? "Within" : "Over"} the {allowed} days allowed. This is the median; nine in ten
          claims were decided within {duration(slowest_s)}.
        </IconText>
      </p>
    </>
  );
}
