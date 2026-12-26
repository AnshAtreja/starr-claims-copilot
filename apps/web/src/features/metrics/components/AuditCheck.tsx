import { ShieldCheckIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/Notice";
import { Section } from "@/components/Section";
import { useAuditCheck } from "../api/metrics";

/** Every audit entry is sealed together with the one before it, so any change shows. */
export function AuditCheck() {
  const { data, error, isFetching, refetch } = useAuditCheck();
  return (
    <Section
      title="Audit trail"
      icon={ShieldCheckIcon}
      colour="text-green"
      hint={
        <p>
          Works out the seal of every entry again, for all claims and from the first entry on. An
          entry that somebody changed, added or took out in between breaks the chain.
        </p>
      }
    >
      <Button
        variant="outline"
        className="self-start"
        busy={isFetching}
        onClick={() => void refetch()}
      >
        Check the audit trail
      </Button>
      {error && <Notice tone="problem">{error.message}</Notice>}
      {data && !isFetching && (
        <Notice tone={data.first_broken === null ? "done" : "problem"}>
          {data.first_broken === null
            ? `All ${data.events} entries are as they were written.`
            : `Entry ${data.first_broken} was changed after it was written.`}
        </Notice>
      )}
    </Section>
  );
}
