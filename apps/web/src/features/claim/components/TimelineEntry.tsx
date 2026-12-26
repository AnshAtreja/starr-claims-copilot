import { cn } from "cn";
import { ShieldAlertIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { clock } from "@/lib/format";
import { auditIcon } from "../auditIcons";
import { actorName, describe } from "../auditWords";
import type { AuditEntry } from "../types";

interface Props {
  entry: AuditEntry;
  day: string | null; // where a new day begins
  leadsOn: boolean; // there is more below it on the same day
}

/** One thing that happened: what, who did it and when. */
export function TimelineEntry({ entry, day, leadsOn }: Props) {
  const { what, more, quote } = describe(entry);
  const { Icon, colour } = auditIcon(entry);
  return (
    <li>
      {day && <h3 className="pb-3 text-xs font-medium text-muted-foreground">{day}</h3>}
      <div className="relative flex gap-3 pb-5">
        {leadsOn && <span aria-hidden className="absolute top-8 bottom-0 left-4 border-l" />}
        <span className="grid size-8 shrink-0 place-items-center rounded-full border bg-card">
          <Icon aria-hidden className={cn("size-4", colour)} />
        </span>
        <div className="grid min-w-0 flex-1 gap-0.5 pt-1.5">
          <div className="flex items-baseline justify-between gap-3">
            <p className="font-medium">{what}</p>
            <time dateTime={entry.at} className="money text-xs text-muted-foreground">
              {clock(entry.at)}
            </time>
          </div>
          <p className="text-muted-foreground">{actorName(entry.actor)}</p>
          {more.map((words) => (
            <p key={words} className="text-muted-foreground">
              {words}
            </p>
          ))}
          {quote && (
            <blockquote className="mt-1 rounded-lg bg-muted px-3 py-2 wrap-anywhere">
              {quote}
            </blockquote>
          )}
          {!entry.intact && (
            <IconText icon={ShieldAlertIcon} colour="text-red">
              Changed after it was written
            </IconText>
          )}
        </div>
      </div>
    </li>
  );
}
