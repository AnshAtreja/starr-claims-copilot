import {
  BotIcon,
  CircleQuestionMarkIcon,
  ClockAlertIcon,
  HourglassIcon,
  IndianRupeeIcon,
  type LucideIcon,
  TriangleAlertIcon,
  UserRoundIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { IconText } from "@/components/IconText";
import { Card } from "@/components/ui/card";
import { duration, rupees, secondsSince } from "@/lib/format";
import type { Metrics } from "../api/metrics";

const time = (seconds: number | null) => (seconds === null ? "Not known yet" : duration(seconds));

export function Facts({ metrics }: { metrics: Metrics }) {
  const { waiting, oldest, late, drafted, turnaround_target_days: allowed } = metrics;
  return (
    <dl className="grid grid-cols-2 gap-4 lg:grid-cols-3">
      <Fact name="Waiting now" icon={HourglassIcon} colour="text-amber">
        {waiting === 0 ? "None" : waiting}
        {oldest && <Detail>the oldest for {duration(secondsSince(oldest))}</Detail>}
        {late > 0 && (
          <Detail>
            <IconText icon={ClockAlertIcon} colour="text-red">
              {late} for longer than the {allowed} days allowed
            </IconText>
          </Detail>
        )}
      </Fact>
      <Fact name="Officer's time on a claim" icon={UserRoundIcon} colour="text-blue">
        {time(metrics.handling_s)}
      </Fact>
      <Fact name="Copilot's time on a claim" icon={BotIcon} colour="text-violet">
        {time(metrics.processing_s)}
      </Fact>
      <Fact name="Cost of the models per claim" icon={IndianRupeeIcon} colour="text-green">
        {metrics.cost_per_claim_inr === null ? "Not known yet" : rupees(metrics.cost_per_claim_inr)}
      </Fact>
      <Fact name="Drafts with a flag" icon={TriangleAlertIcon} colour="text-amber">
        {metrics.flagged} of {drafted}
      </Fact>
      <Fact name="Drafts that are queries" icon={CircleQuestionMarkIcon} colour="text-blue">
        {metrics.queries} of {drafted}
      </Fact>
    </dl>
  );
}

interface FactProps {
  name: string;
  icon: LucideIcon;
  colour: string; // the icon's
  children: ReactNode;
}

function Fact({ name, icon, colour, children }: FactProps) {
  return (
    <Card size="sm" className="gap-1.5 px-(--card-spacing)">
      <dt className="text-muted-foreground">
        <IconText icon={icon} colour={colour}>
          {name}
        </IconText>
      </dt>
      <dd className="text-xl font-semibold">{children}</dd>
    </Card>
  );
}

function Detail({ children }: { children: ReactNode }) {
  return <span className="block text-sm font-normal">{children}</span>;
}
