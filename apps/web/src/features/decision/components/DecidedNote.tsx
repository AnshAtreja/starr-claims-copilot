import { Link } from "react-router";
import { Button } from "@/components/ui/Button";
import { DecisionMark } from "@/components/ui/DecisionMark";
import type { DraftedClaim } from "@/features/claim/types";
import { useNextClaim } from "@/features/queue/api/queue";
import { moment, rupees } from "@/lib/format";

interface Props {
  claim: DraftedClaim;
  decision: NonNullable<DraftedClaim["decision"]>;
  onChange: () => void;
}

/** What was decided, whether the core system has it, and the way to the next claim. */
export function DecidedNote({ claim, decision, onChange }: Props) {
  const next = useNextClaim(claim.id).data;
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <div role="status">
        <p className="flex flex-wrap items-center gap-x-3 text-lead font-semibold">
          <DecisionMark decision={decision.decision} />
          <span className="money">{rupees(decision.payable)}</span>
        </p>
        <p>
          <span className="font-medium text-sign">{decision.decided_by}</span>,{" "}
          {moment(decision.decided_at)}
          {decision.on_another_copy && ", on another copy of this claim"}
        </p>
        <p className="text-soft">{delivery(claim, decision)}</p>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Button look="quiet" onClick={onChange}>
          Change the decision
        </Button>
        {next && (
          <Link
            to={`/claims/${next.id}`}
            className="rounded-control bg-sign px-4 py-2 font-semibold text-sheet hover:bg-sign-deep"
          >
            Next claim: {next.external_id}
          </Link>
        )}
      </div>
    </div>
  );
}

function delivery(claim: DraftedClaim, decision: Props["decision"]): string {
  if (decision.core_reference) return `The core system has it: ${decision.core_reference}`;
  if (claim.status === "sync_retrying") return "The core system is not answering. We keep trying.";
  return "On its way to the core system";
}
