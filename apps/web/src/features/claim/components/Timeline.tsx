import { dateOf, weekday } from "@/lib/format";
import type { AuditEntry } from "../types";
import { TimelineEntry } from "./TimelineEntry";

const DAY_MS = 86_400_000;

/** What happened, the latest first, under the day on which it did. */
export function Timeline({ entries }: { entries: AuditEntry[] }) {
  const days = entries.map(({ at }) => dateOf(at));
  return (
    <ol>
      {entries.map((entry, index) => {
        const day = days[index] ?? "";
        return (
          <TimelineEntry
            key={entry.id}
            entry={entry}
            day={day === days[index - 1] ? null : dayName(day)}
            leadsOn={day === days[index + 1]}
          />
        );
      })}
    </ol>
  );
}

function dayName(date: string, now = Date.now()): string {
  if (date === dateOf(now)) return "Today";
  if (date === dateOf(now - DAY_MS)) return "Yesterday";
  return weekday(date);
}
