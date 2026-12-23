import { CircleCheckIcon, RefreshCwIcon, SendIcon } from "lucide-react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { DecisionBadge } from "@/components/DecisionBadge";
import { IconText } from "@/components/IconText";
import { buttonVariants } from "@/components/ui/button";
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
        <p className="flex flex-wrap items-center gap-x-3 text-lg font-semibold">
          <DecisionBadge decision={decision.decision} />
          <span className="money">{rupees(decision.payable)}</span>
        </p>
        <p>
          <span className="font-medium">{decision.decided_by}</span>, {moment(decision.decided_at)}
          {decision.on_another_copy && ", on another copy of this claim"}
        </p>
        <p>{delivery(claim, decision)}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" onClick={onChange}>
          Change the decision
        </Button>
        {next && (
          <Link to={`/claims/${next.id}`} className={buttonVariants()}>
            Next claim: {next.external_id}
          </Link>
        )}
      </div>
    </div>
  );
}

function delivery(claim: DraftedClaim, decision: Props["decision"]) {
  if (decision.core_reference) {
    return (
      <IconText icon={CircleCheckIcon} colour="text-green">
        The core system has it: {decision.core_reference}
      </IconText>
    );
  }
  if (claim.status === "sync_retrying") {
    return (
      <IconText icon={RefreshCwIcon} colour="text-amber">
        The core system is not answering. We keep trying.
      </IconText>
    );
  }
  return (
    <IconText icon={SendIcon} colour="text-blue">
      On its way to the core system
    </IconText>
  );
}
