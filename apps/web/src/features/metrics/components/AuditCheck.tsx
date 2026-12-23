import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { useAuditCheck } from "../api/metrics";

/** Every audit entry is sealed together with the one before it, so any change shows. */
export function AuditCheck() {
  const { data, error, isFetching, refetch } = useAuditCheck();
  return (
    <section aria-label="Audit trail" className="grid justify-items-start gap-3">
      <Button busy={isFetching} onClick={() => void refetch()}>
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
    </section>
  );
}
