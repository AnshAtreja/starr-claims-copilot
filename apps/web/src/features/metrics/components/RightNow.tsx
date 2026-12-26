import {
  CircleAlertIcon,
  CircleCheckIcon,
  ClockAlertIcon,
  ClockIcon,
  HourglassIcon,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { IconText } from "@/components/IconText";
import { Section } from "@/components/Section";
import { count, duration, secondsSince } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { Figure } from "./Figure";

const LINK = "underline decoration-input underline-offset-4 hover:decoration-foreground";
const has = (claims: number) => (claims === 1 ? "has" : "have");

/** What somebody should see to today, each with the way there. */
export function RightNow({ metrics }: { metrics: Metrics }) {
  const { waiting, oldest, late, due_soon, failed, undelivered } = metrics;
  return (
    <Section title="Right now" icon={HourglassIcon} colour="text-amber">
      <Figure value={waiting === 0 ? "None" : count(waiting)}>
        {waiting === 1 ? "claim waits" : "claims wait"} for a decision
        {oldest && `, the oldest for ${duration(secondsSince(oldest))}`}
      </Figure>
      <ul className="grid gap-2">
        {late > 0 && (
          <Item icon={ClockAlertIcon}>
            <Link to="/" className={LINK}>
              {count(late)} {has(late)} waited longer
            </Link>{" "}
            than the {metrics.turnaround_target_days} days allowed
          </Item>
        )}
        {due_soon > 0 && (
          <Item icon={ClockIcon} colour="text-amber">
            <Link to="/" className={LINK}>
              {count(due_soon)} will be late
            </Link>{" "}
            within the next 24 hours
          </Item>
        )}
        {failed > 0 && (
          <Item icon={CircleAlertIcon}>
            <Link to="/?view=processing" className={LINK}>
              {count(failed)} could not be read
            </Link>
          </Item>
        )}
        {undelivered > 0 && <Undelivered metrics={metrics} />}
        {late + due_soon + failed + undelivered === 0 && (
          <Item icon={CircleCheckIcon} colour="text-green">
            Nothing is late or stuck.
          </Item>
        )}
      </ul>
    </Section>
  );
}

function Undelivered({ metrics }: { metrics: Metrics }) {
  const { undelivered, undelivered_claims: named } = metrics;
  const others = undelivered - named.length;
  return (
    <Item icon={CircleAlertIcon}>
      The core system did not take the decision on{" "}
      {named.map(({ id, external_id }, index) => (
        <span key={id}>
          {index > 0 && (index === named.length - 1 && others === 0 ? " and " : ", ")}
          <Link to={`/claims/${id}`} className={LINK}>
            {external_id}
          </Link>
        </span>
      ))}
      {others > 0 && ` and ${count(others)} more`}. Tell IT support.
    </Item>
  );
}

function Item(props: { icon: LucideIcon; colour?: string; children: ReactNode }) {
  const { icon, colour = "text-red", children } = props;
  return (
    <li>
      <IconText icon={icon} colour={colour}>
        <span>{children}</span>
      </IconText>
    </li>
  );
}
