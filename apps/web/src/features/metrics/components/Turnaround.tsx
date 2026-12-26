import { CircleCheckIcon, ClockAlertIcon, TimerIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { Section } from "@/components/Section";
import { count, duration } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { Bar } from "./Bar";
import { Change } from "./Change";
import { Figure } from "./Figure";

const DAY_S = 86_400;

/** The number the pilot is about: from receiving a claim to deciding it. */
export function Turnaround({ metrics }: { metrics: Metrics }) {
  return (
    <Section
      title="Turnaround"
      icon={TimerIcon}
      colour="text-blue"
      hint={
        <p>
          The median is the claim in the middle: half of them were decided faster, and half took
          longer. One claim that lay for a week hardly moves it.
        </p>
      }
    >
      <Median metrics={metrics} />
    </Section>
  );
}

function Median({ metrics }: { metrics: Metrics }) {
  const { turnaround_s, decided, in_time, turnaround_target_days: allowed } = metrics;
  if (turnaround_s === null) return <p>No claim has been decided in this time.</p>;
  const isAll = in_time === decided;
  return (
    <>
      <Figure value={duration(turnaround_s)}>
        from receiving a claim to deciding it, as the median
      </Figure>
      <div className="flex items-center gap-3">
        <div className="flex-1 overflow-hidden rounded-[4px] bg-secondary">
          <Bar value={turnaround_s} of={allowed * DAY_S} />
        </div>
        {allowed} days
      </div>
      <IconText
        icon={isAll ? CircleCheckIcon : ClockAlertIcon}
        colour={isAll ? "text-green" : "text-amber"}
      >
        {isAll ? `All ${count(decided)}` : `${count(in_time)} of ${count(decided)}`} decided within
        the {allowed} days allowed
      </IconText>
      <Change
        kind="time"
        now={turnaround_s}
        before={metrics.before.turnaround_s}
        days={metrics.days}
      />
    </>
  );
}
