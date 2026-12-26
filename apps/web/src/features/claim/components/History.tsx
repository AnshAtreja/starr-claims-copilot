import { HistoryIcon, ShieldAlertIcon, ShieldCheckIcon } from "lucide-react";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import { IconText } from "@/components/IconText";
import { Loading } from "@/components/Loading";
import { Section } from "@/components/Section";
import { LinesSkeleton } from "@/components/Skeletons";
import { Button } from "@/components/ui/button";
import { useHistory } from "../api/claim";
import type { AuditEntry, Claim } from "../types";
import { Timeline } from "./Timeline";

const HINT = (
  <>
    <p>What the copilot and people decided or changed on this claim, the latest first.</p>
    <p>
      Nobody can edit or delete an entry. Each one is sealed together with the entry before it, so a
      change would show here.
    </p>
  </>
);

/** The claim's audit trail, asked for only where it is shown. */
export function History({ claim }: { claim: Claim }) {
  return (
    <Section title="What happened" icon={HistoryIcon} colour="text-violet" hint={HINT}>
      <Entries claim={claim} />
    </Section>
  );
}

function Entries({ claim }: { claim: Claim }) {
  const history = useHistory(claim);
  const entries = history.data?.pages.flatMap((page) => page.entries) ?? [];
  if (history.isPending) {
    return (
      <Loading what="the history">
        <LinesSkeleton lines={6} />
      </Loading>
    );
  }
  return (
    <>
      <Timeline entries={entries} />
      {history.isError ? (
        <CouldNotLoad
          what={history.isFetchNextPageError ? "What came before" : "The history"}
          why={history.error.message}
          isTrying={history.isFetching}
          onRetry={history.isFetchNextPageError ? history.fetchNextPage : history.refetch}
        />
      ) : (
        <>
          {history.hasNextPage && (
            <Button
              variant="outline"
              className="mb-5"
              busy={history.isFetchingNextPage}
              onClick={() => void history.fetchNextPage()}
            >
              Show earlier
            </Button>
          )}
          <Seal entries={entries} />
        </>
      )}
    </>
  );
}

function Seal({ entries }: { entries: AuditEntry[] }) {
  const changed = entries.filter((entry) => !entry.intact).length;
  return (
    <p className="border-t pt-3">
      {changed === 0 ? (
        <IconText icon={ShieldCheckIcon} colour="text-green">
          Sealed, and nothing here has been changed since
        </IconText>
      ) : (
        <IconText icon={ShieldAlertIcon} colour="text-red">
          Changed after it was written: {changed} of these {entries.length} entries. Tell your
          supervisor.
        </IconText>
      )}
    </p>
  );
}
