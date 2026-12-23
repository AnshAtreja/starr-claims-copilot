import { type ReactNode, useId, useState } from "react";
import { Loading } from "@/components/ui/Loading";
import { Notice } from "@/components/ui/Notice";
import { Select } from "@/components/ui/Select";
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
  if (error) return <Notice tone="problem">{error.message}</Notice>;
  if (!metrics) return <Loading what="the metrics" />;

  const { accepted = 0, settled = 0, overridden = 0 } = metrics.decided_by_kind;
  const answered = accepted + overridden;
  return (
    <div className="px-4 py-4 sm:px-6">
      <title>Metrics, Starr Health claims</title>
      <div className="rounded-paper bg-sheet px-6 py-6 sm:px-8">
        <header className="flex flex-wrap items-center justify-between gap-4 pb-6">
          <h1 className="text-title font-semibold font-stretch-semi-expanded">Metrics</h1>
          <label className="flex items-center gap-2">
            The last
            <Select
              value={days}
              onChange={(event) => setDays(Number(event.target.value))}
              className="rounded-control border border-edge bg-sheet px-3 py-1.5"
            >
              {RANGES.map((range) => (
                <option key={range} value={range}>
                  {range} days
                </option>
              ))}
            </Select>
          </label>
        </header>
        <div className="grid gap-x-16 gap-y-10 lg:grid-cols-2">
          <div className="grid content-start gap-10">
            <Turnaround metrics={metrics} />
            <Facts metrics={metrics} />
            {isSupervisor && <AuditCheck />}
          </div>
          <div className="grid content-start gap-10">
            <Part title="What officers did with the drafts">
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
            </Part>
            <Part title="Why they decided otherwise">
              <Tally
                rows={Object.entries(metrics.reasons).map(([code, count]) => ({
                  name: REASON_CODES[code as keyof typeof REASON_CODES],
                  count,
                }))}
                empty="Nobody has departed from a draft in this time."
              />
            </Part>
            <Part title="Day by day">
              <Daily days={metrics.daily} />
            </Part>
          </div>
        </div>
      </div>
    </div>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="grid gap-3">
      <h2 id={id} className="text-lead font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}
