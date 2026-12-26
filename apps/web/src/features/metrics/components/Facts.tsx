import {
  IndianRupeeIcon,
  type LucideIcon,
  UserRoundCheckIcon,
  UserRoundPenIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Hint } from "@/components/Hint";
import { IconText } from "@/components/IconText";
import { Card } from "@/components/ui/card";
import { count } from "@/lib/format";
import type { Metrics } from "../api/metrics";
import { KINDS } from "../kinds";
import { Change } from "./Change";

/** What the officer who looks has done, how often the copilot is right, and what it costs. */
export function Facts({ metrics }: { metrics: Metrics }) {
  const { before, days, decided, mine, mine_today } = metrics;
  const { accepted = 0, overridden = 0 } = metrics.decided_by_kind;
  return (
    <dl className="grid grid-cols-2 gap-4 max-lg:*:first:col-span-2 lg:grid-cols-3">
      <Fact name="Claims you decided" icon={UserRoundPenIcon} colour="text-blue">
        <span className="text-2xl font-semibold">{count(mine)}</span>
        <span>
          of {count(decided)} by everybody, {count(mine_today)} of yours today
        </span>
      </Fact>
      <Fact
        name="Drafts kept"
        icon={UserRoundCheckIcon}
        colour="text-green"
        hint="How often officers decided just as the copilot had drafted. Drafts that raised a query are not counted, because there the copilot gave no answer."
      >
        <Value kind="share" now={kept(metrics)} before={kept(before)} days={days}>
          {count(accepted)} of {count(accepted + overridden)} drafted answers
        </Value>
      </Fact>
      <Fact
        name="Cost of the AI per claim"
        icon={IndianRupeeIcon}
        colour="text-green"
        hint="What was paid for the AI models, divided by the claims they drafted. The server is not in it."
      >
        <Value kind="money" now={cost(metrics)} before={cost(before)} days={days} />
      </Fact>
    </dl>
  );
}

/** The share of the copilot's answers that officers kept. A query is not an answer. */
function kept({ decided_by_kind }: Metrics["before"]): number | null {
  const { accepted = 0, overridden = 0 } = decided_by_kind;
  return accepted + overridden === 0 ? null : accepted / (accepted + overridden);
}

function cost({ cost_per_claim_inr: each }: Metrics["before"]): number | null {
  return each === null ? null : Number(each);
}

interface FactProps {
  name: string;
  icon: LucideIcon;
  colour: string; // the icon's
  hint?: string;
  children: ReactNode;
}

function Fact({ name, icon, colour, hint, children }: FactProps) {
  return (
    <Card size="sm" className="gap-1.5 px-(--card-spacing)">
      <dt className="flex items-center gap-2 text-muted-foreground">
        <IconText icon={icon} colour={colour}>
          <span>{name}</span>
        </IconText>
        {hint && <Hint about={name}>{hint}</Hint>}
      </dt>
      <dd className="grid gap-1">{children}</dd>
    </Card>
  );
}

function Value({ children, ...change }: Parameters<typeof Change>[0] & { children?: ReactNode }) {
  const { kind, now } = change;
  if (now === null) return <span className="text-muted-foreground">Not known yet</span>;
  return (
    <>
      <span className="text-2xl font-semibold">{KINDS[kind].show(now)}</span>
      {children && <span>{children}</span>}
      <Change {...change} />
    </>
  );
}
