import { CalendarDaysIcon, MessageSquareTextIcon, UserRoundCheckIcon } from "lucide-react";
import { useState } from "react";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import { Loading } from "@/components/Loading";
import { Section } from "@/components/Section";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { useSession } from "@/features/session/api/session";
import { count } from "@/lib/format";
import { REASON_CODES } from "@/lib/words";
import { useMetrics } from "../api/metrics";
import { inWeeks, period } from "../period";
import { AuditCheck } from "./AuditCheck";
import { Daily } from "./Daily";
import { Facts } from "./Facts";
import { Flags } from "./Flags";
import { MetricsSkeleton } from "./MetricsSkeleton";
import { Outcomes } from "./Outcomes";
import { RightNow } from "./RightNow";
import { Tally } from "./Tally";
import { Turnaround } from "./Turnaround";

const RANGES = [7, 30, 91]; // whole weeks, where the days are shown as weeks

export function MetricsPage() {
  const [days, setDays] = useState(30);
  const { data: metrics, error, isFetching, refetch } = useMetrics(days);
  const isSupervisor = useSession().data?.role === "supervisor";
  if (!metrics) {
    if (!error) {
      return (
        <Loading what="the metrics">
          <MetricsSkeleton />
        </Loading>
      );
    }
    return (
      <div className="p-4 sm:p-6">
        <CouldNotLoad
          what="The metrics"
          why={error.message}
          isTrying={isFetching}
          onRetry={refetch}
        />
      </div>
    );
  }

  const { accepted = 0, settled = 0, overridden = 0 } = metrics.decided_by_kind;
  return (
    <div className="mx-auto grid max-w-6xl grid-cols-1 gap-4 p-4 sm:p-6">
      <title>Metrics, Starr Health claims</title>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Metrics</h1>
        <Label>
          The last
          <NativeSelect value={days} onChange={(event) => setDays(Number(event.target.value))}>
            {RANGES.map((range) => (
              <option key={range} value={range}>
                {period(range)}
              </option>
            ))}
          </NativeSelect>
        </Label>
      </header>
      <div className="grid gap-4 lg:grid-cols-2">
        <RightNow metrics={metrics} />
        <Turnaround metrics={metrics} />
      </div>
      <Facts metrics={metrics} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Outcomes outcomes={metrics.outcomes} />
        <Flags metrics={metrics} />
        <Section
          title="What officers did with the drafts"
          icon={UserRoundCheckIcon}
          colour="text-green"
        >
          <p>
            {count(metrics.queries)} of {count(metrics.drafted)} drafts are queries, which the
            copilot leaves to an officer.
          </p>
          <Tally
            rows={[
              { name: "Decided as drafted", count: accepted },
              { name: "Settled a drafted query", count: settled },
              { name: "Decided otherwise", count: overridden },
            ]}
          />
        </Section>
        <Section
          title="Why they decided otherwise"
          icon={MessageSquareTextIcon}
          colour="text-violet"
        >
          <Tally
            rows={Object.entries(metrics.reasons).map(([code, times]) => ({
              name: REASON_CODES[code as keyof typeof REASON_CODES],
              count: times,
            }))}
            empty="Nobody has departed from a draft in this time."
          />
        </Section>
      </div>
      <Section
        title={inWeeks(metrics.days) ? "Week by week" : "Day by day"}
        icon={CalendarDaysIcon}
        colour="text-teal"
      >
        <Daily days={metrics.daily} />
      </Section>
      {isSupervisor && <AuditCheck />}
    </div>
  );
}
