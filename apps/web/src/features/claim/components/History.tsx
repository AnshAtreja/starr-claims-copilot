import { HistoryIcon, ShieldAlertIcon, ShieldCheckIcon } from "lucide-react";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import { IconText } from "@/components/IconText";
import { Loading } from "@/components/Loading";
import { Section } from "@/components/Section";
import { LinesSkeleton } from "@/components/Skeletons";
import { moment } from "@/lib/format";
import { useHistory } from "../api/claim";
import { auditIcon } from "../auditIcons";
import { actorName, describe } from "../auditWords";
import type { AuditEntry, Claim } from "../types";

const HEAD = { title: "History", icon: HistoryIcon, colour: "text-violet" };

/** The claim's audit trail. Entries are never edited, and one that was would show here. */
export function History({ claim }: { claim: Claim }) {
  const history = useHistory(claim);
  if (history.isError) {
    return (
      <Section {...HEAD}>
        <CouldNotLoad
          what="The history"
          why={history.error.message}
          isTrying={history.isFetching}
          onRetry={history.refetch}
        />
      </Section>
    );
  }
  if (history.isPending) {
    return (
      <Section {...HEAD}>
        <Loading what="the history">
          <LinesSkeleton lines={4} />
        </Loading>
      </Section>
    );
  }
  const intact = history.data.every((entry) => entry.intact);
  return (
    <Section {...HEAD}>
      <ol className="grid gap-3">
        {history.data.map((entry) => (
          <Entry key={entry.id} entry={entry} />
        ))}
      </ol>
      <p className="border-t pt-3">
        {intact ? (
          <IconText icon={ShieldCheckIcon} colour="text-green">
            Every entry carries a seal, and none has been changed.
          </IconText>
        ) : (
          <IconText icon={ShieldAlertIcon} colour="text-red">
            An entry was changed after it was written. Tell your supervisor.
          </IconText>
        )}
      </p>
    </Section>
  );
}

function Entry({ entry }: { entry: AuditEntry }) {
  const { what, said } = describe(entry);
  const { Icon, colour } = auditIcon(entry.event_type);
  return (
    <li className="flex gap-3">
      <Icon aria-hidden className={`mt-0.5 size-4 ${colour}`} />
      <div>
        <p>{what}</p>
        {said.filter(Boolean).map((words) => (
          <p key={words}>{words}</p>
        ))}
        {!entry.intact && (
          <IconText icon={ShieldAlertIcon} colour="text-red">
            Changed after it was written
          </IconText>
        )}
        <p className="text-muted-foreground">
          {actorName(entry.actor)}, <time dateTime={entry.at}>{moment(entry.at)}</time>
        </p>
      </div>
    </li>
  );
}
