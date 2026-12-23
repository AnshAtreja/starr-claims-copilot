import { Loading } from "@/components/ui/Loading";
import { moment } from "@/lib/format";
import { useHistory } from "../api/claim";
import { actorName, describe } from "../auditWords";
import type { AuditEntry, Claim } from "../types";
import { Section } from "./Section";

/** The claim's audit trail. Entries are never edited, and one that was would show here. */
export function History({ claim }: { claim: Claim }) {
  const history = useHistory(claim);
  if (history.isError) return <Section title="History">{history.error.message}</Section>;
  if (history.isPending) return <Loading what="the history" />;
  const intact = history.data.every((entry) => entry.intact);
  return (
    <Section title="History">
      <ol className="grid gap-2.5">
        {history.data.map((entry) => (
          <Entry key={entry.id} entry={entry} />
        ))}
      </ol>
      <p className={intact ? "text-small text-soft" : "font-medium text-pencil"}>
        {intact
          ? "Every entry carries a seal, and none has been changed."
          : "An entry was changed after it was written. Tell your supervisor."}
      </p>
    </Section>
  );
}

function Entry({ entry }: { entry: AuditEntry }) {
  const { what, said } = describe(entry);
  const who = actorName(entry.actor);
  return (
    <li className="grid gap-x-4 sm:grid-cols-[8.5rem_7rem_1fr]">
      <time dateTime={entry.at} className="text-soft">
        {moment(entry.at)}
      </time>
      <p className={`font-medium ${who === "Copilot" ? "" : "text-sign"}`}>{who}</p>
      <div>
        <p>{what}</p>
        {said.filter(Boolean).map((words) => (
          <p key={words} className="text-small text-soft">
            {words}
          </p>
        ))}
        {!entry.intact && <p className="font-medium text-pencil">Changed after it was written</p>}
      </div>
    </li>
  );
}
