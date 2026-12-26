import { CalendarDaysIcon, MessageSquareTextIcon, UserRoundCheckIcon } from "lucide-react";
import { useState } from "react";
import { Loading } from "@/components/Loading";
import { Notice } from "@/components/Notice";
import { Section } from "@/components/Section";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { useSession } from "@/features/session/api/session";
import { REASON_CODES } from "@/lib/words";
import { useMetrics } from "../api/metrics";
import { AuditCheck } from "./AuditCheck";
import { Daily } from "./Daily";
import { Facts } from "./Facts";
import { Tally } from "./Tally";
import { Turnaround } from "./Turnaround";

const RANGES = [7, 30, 90];

export function MetricsPage() {
  const [days, setDays] = useState(30);
  const { data: metrics, error } = useMetrics(days);
  const isSupervisor = useSession().data?.role === "supervisor";
  if (error) {
    return (
      <div className="p-4 sm:p-6">
        <Notice tone="problem">{error.message}</Notice>
      </div>
    );
  }
  if (!metrics) return <Loading what="the metrics">{null}</Loading>;

  const { accepted = 0, settled = 0, overridden = 0 } = metrics.decided_by_kind;
  const answered = accepted + overridden;
  return (
    <div className="mx-auto grid max-w-5xl grid-cols-1 gap-4 p-4 sm:p-6">
      <title>Metrics, Starr Health claims</title>
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Metrics</h1>
        <Label>
          The last
          <NativeSelect value={days} onChange={(event) => setDays(Number(event.target.value))}>
            {RANGES.map((range) => (
              <option key={range} value={range}>
                {range} days
              </option>
            ))}
          </NativeSelect>
        </Label>
      </header>
      <Turnaround metrics={metrics} />
      <Facts metrics={metrics} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Section
          title="What officers did with the drafts"
          icon={UserRoundCheckIcon}
          colour="text-green"
        >
          {answered > 0 && (
            <p>
              Officers kept {accepted} of {answered} drafted answers (
              {Math.round((accepted / answered) * 100)}%).
            </p>
          )}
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
            rows={Object.entries(metrics.reasons).map(([code, count]) => ({
              name: REASON_CODES[code as keyof typeof REASON_CODES],
              count,
            }))}
            empty="Nobody has departed from a draft in this time."
          />
        </Section>
      </div>
      <Section title="Day by day" icon={CalendarDaysIcon} colour="text-teal">
        <Daily days={metrics.daily} />
      </Section>
      {isSupervisor && <AuditCheck />}
    </div>
  );
}
