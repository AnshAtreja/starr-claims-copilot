import { CircleAlertIcon, CircleCheckIcon, RefreshCwIcon, SendIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { DecisionBadge } from "@/components/DecisionBadge";
import { IconText } from "@/components/IconText";
import { Notice } from "@/components/Notice";
import type { DraftedClaim } from "@/features/claim/types";
import { useNextClaim } from "@/features/queue/hooks/useNextClaim";
import { moment, rupees } from "@/lib/format";

interface Props {
  claim: DraftedClaim;
  decision: NonNullable<DraftedClaim["decision"]>;
  onChange: () => void;
  aside: ReactNode;
}

/** What was decided, whether the core system has it, and the way to the next claim. */
export function DecidedNote({ claim, decision, onChange, aside }: Props) {
  const next = useNextClaim();
  return (
    <div className="grid gap-3 appear">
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
        <Button busy={next.isPending} onClick={next.open}>
          Next claim
        </Button>
        <Button variant="outline" onClick={onChange}>
          Change the decision
        </Button>
        <div className="ml-auto">{aside}</div>
      </div>
      {next.problem ? (
        <Notice tone="problem">{next.problem}</Notice>
      ) : (
        <p role="status" className="text-xs text-muted-foreground">
          {next.says}
        </p>
      )}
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
  if (decision.given_up) {
    return (
      <IconText icon={CircleAlertIcon} colour="text-red">
        The core system did not take it, and we have stopped trying. Tell IT support.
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
